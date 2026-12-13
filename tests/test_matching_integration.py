import io
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
from fastapi.testclient import TestClient

from src.app import app
from src.services.processing.cv_structure import Line


class TestMatchingIntegration(unittest.TestCase):
    def test_end_to_end_matching_api_flow(self):
        client = TestClient(app)

        cv_lines = [
            Line(text="SKILLS", size=13.0, bold=True, page=1),
            Line(text="Python, FastAPI, PostgreSQL, Docker", size=10.5, bold=False, page=1),
            Line(text="EXPERIENCE", size=13.0, bold=True, page=1),
            Line(text="Developed scalable REST APIs using FastAPI and PostgreSQL.", size=10.5, bold=False, page=1),
        ]
        fake_jobs = [
            {
                "id": 77,
                "title": "Backend Engineer",
                "company": "Integration Co",
                "location": "Remote",
                "experience": "1-2 years",
                "url": "https://example.com/77",
                "posted_date": None,
                "created_at": None,
            }
        ]
        fake_jd_map = {
            77: [
                {
                    "chunk_index": 0,
                    "category": "REQUIREMENT",
                    "text": "Strong Python and FastAPI experience.",
                    "embedding": np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32),
                },
                {
                    "chunk_index": 1,
                    "category": "RESPONSIBILITY",
                    "text": "Design PostgreSQL schemas.",
                    "embedding": np.array([0.8, 0.6, 0.0, 0.0], dtype=np.float32),
                },
            ]
        }

        def fake_encode(texts):
            vecs = np.zeros((len(texts), 4), dtype=np.float32)
            for i in range(len(texts)):
                vecs[i, 0] = 1.0
            return vecs

        mock_doc = MagicMock()
        mock_doc.__len__.return_value = 1
        mock_ctx = MagicMock()
        mock_ctx.__enter__.return_value = mock_doc
        mock_ctx.__exit__.return_value = False

        with (
            patch("src.controllers.matching_controller.pymupdf.open", return_value=mock_ctx),
            patch("src.services.matching.matching_service.read_pdf_lines", return_value=cv_lines),
            patch("src.services.matching.matching_service.encode_texts", side_effect=fake_encode),
            patch("src.services.matching.matching_service.get_matchable_jobs", return_value=fake_jobs),
            patch("src.services.matching.matching_service.get_jd_embeddings_for_jobs", return_value=fake_jd_map),
        ):
            files = {"file": ("cv.pdf", io.BytesIO(b"%PDF-1.4\n%fake"), "application/pdf")}
            res = client.post("/api/recommend-cv", files=files)

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["total_matches"], 1)
        job = body["data"][0]
        self.assertEqual(job["id"], 77)
        self.assertEqual(job["rank"], 1)
        self.assertEqual(len(job["_details"]), 2)
        self.assertAlmostEqual(job["_evidence"]["overall_score"], 0.90, places=4)


if __name__ == "__main__":
    unittest.main()

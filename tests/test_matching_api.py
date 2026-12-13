import io
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from src.app import app


class TestMatchingAPI(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_1_invalid_non_pdf_file(self):
        files = {"file": ("resume.txt", io.BytesIO(b"not a pdf"), "text/plain")}
        res = self.client.post("/api/recommend-cv", files=files)
        self.assertEqual(res.status_code, 400)

    def test_2_missing_file_returns_422(self):
        res = self.client.post("/api/recommend-cv")
        self.assertEqual(res.status_code, 422)

    def test_3_valid_request_and_full_details(self):
        details = [
            {
                "jd_index": i,
                "cv_index": i % 3,
                "category": "REQUIREMENT" if i < 5 else "RESPONSIBILITY",
                "similarity": 0.80 if i > 0 else 0.20,
                "jd_text": f"JD chunk {i}",
                "cv_text": f"CV chunk {i % 3}",
                "best_match_status": "MATCHED",
            }
            for i in range(8)
        ]
        mock_results = [
            {
                "id": 101,
                "title": "Backend Engineer",
                "company": "Acme",
                "location": "Remote",
                "experience": "1-3 years",
                "url": "https://example.com/101",
                "_score": 0.725,
                "rank": 1,
                "_details": details,
                "_evidence": {
                    "total_core_chunks": 8,
                    "overall_score": 0.725,
                    "evidence_status": "SUFFICIENT_EVIDENCE",
                },
            }
        ]

        mock_doc = MagicMock()
        mock_doc.__len__.return_value = 1
        mock_ctx = MagicMock()
        mock_ctx.__enter__.return_value = mock_doc
        mock_ctx.__exit__.return_value = False

        with (
            patch("src.controllers.matching_controller.pymupdf.open", return_value=mock_ctx),
            patch(
                "src.services.matching.matching_service.recommend_jobs_for_cv",
                return_value=mock_results,
            ),
        ):
            files = {"file": ("cv.pdf", io.BytesIO(b"%PDF-1.4\n%fake"), "application/pdf")}
            res = self.client.post("/api/recommend-cv", files=files)

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["filename"], "cv.pdf")
        self.assertEqual(body["total_matches"], 1)
        job = body["data"][0]
        self.assertNotIn("_score", job)
        self.assertEqual(len(job["_details"]), 8)
        self.assertAlmostEqual(job["_details"][0]["similarity"], 0.20, places=5)

    def test_4_single_chunk_low_evidence_preserved(self):
        mock_results = [
            {
                "id": 102,
                "title": "AI Engineer",
                "company": "Beta",
                "location": "Remote",
                "experience": "N/A",
                "url": "",
                "_score": 0.90,
                "rank": 1,
                "_details": [
                    {
                        "jd_index": 0,
                        "cv_index": 0,
                        "category": "REQUIREMENT",
                        "similarity": 0.90,
                        "jd_text": "Python",
                        "cv_text": "Python",
                        "best_match_status": "MATCHED",
                    }
                ],
                "_evidence": {
                    "total_core_chunks": 1,
                    "overall_score": 0.90,
                    "evidence_status": "SINGLE_CHUNK_LOW_EVIDENCE",
                    "evidence_warning": "LOW EVIDENCE",
                },
            }
        ]
        mock_doc = MagicMock()
        mock_doc.__len__.return_value = 1
        mock_ctx = MagicMock()
        mock_ctx.__enter__.return_value = mock_doc
        mock_ctx.__exit__.return_value = False

        with (
            patch("src.controllers.matching_controller.pymupdf.open", return_value=mock_ctx),
            patch(
                "src.services.matching.matching_service.recommend_jobs_for_cv",
                return_value=mock_results,
            ),
        ):
            files = {"file": ("cv.pdf", io.BytesIO(b"%PDF-1.4\n%fake"), "application/pdf")}
            res = self.client.post("/api/recommend-cv", files=files)

        self.assertEqual(res.status_code, 200)
        ev = res.json()["data"][0]["_evidence"]
        self.assertEqual(ev["evidence_status"], "SINGLE_CHUNK_LOW_EVIDENCE")

    def test_5_internal_error_hides_traceback(self):
        mock_doc = MagicMock()
        mock_doc.__len__.return_value = 1
        mock_ctx = MagicMock()
        mock_ctx.__enter__.return_value = mock_doc
        mock_ctx.__exit__.return_value = False

        with (
            patch("src.controllers.matching_controller.pymupdf.open", return_value=mock_ctx),
            patch(
                "src.services.matching.matching_service.recommend_jobs_for_cv",
                side_effect=RuntimeError("DB secret password leaked"),
            ),
        ):
            files = {"file": ("cv.pdf", io.BytesIO(b"%PDF-1.4\n%fake"), "application/pdf")}
            res = self.client.post("/api/recommend-cv", files=files)

        self.assertEqual(res.status_code, 500)
        self.assertNotIn("DB secret password leaked", res.text)
        self.assertNotIn("Traceback", res.text)


if __name__ == "__main__":
    unittest.main()

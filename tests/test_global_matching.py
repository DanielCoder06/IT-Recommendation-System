import inspect
import re
import unittest
from pathlib import Path

import numpy as np

from src.services.matching import chunk_job_scorer, matching_service
from src.services.matching.chunk_job_scorer import (
    calculate_job_score,
    compute_evidence_summary,
    match_jd_cv_chunks,
)


ROOT_DIR = Path(__file__).resolve().parents[1]


class TestRefinedIndependentBestMatch(unittest.TestCase):
    def _make_jd_chunks(self, count: int) -> list[dict]:
        categories = ["REQUIREMENT", "RESPONSIBILITY"]
        return [
            {
                "chunk_index": i,
                "category": categories[i % 2],
                "text": f"JD chunk full text {i}: detailed requirement/responsibility content.",
            }
            for i in range(count)
        ]

    def _make_cv_chunks(self, count: int) -> list[str]:
        return [
            f"CV chunk full text {i}: detailed experience and skills content."
            for i in range(count)
        ]

    def test_1_independent_best_match_3_jd_4_cv(self):
        jd_chunks = self._make_jd_chunks(3)
        cv_chunks = self._make_cv_chunks(4)
        sim_matrix = np.array(
            [
                [0.20, 0.90, 0.10, 0.30],
                [0.80, 0.30, 0.40, 0.25],
                [0.10, 0.20, 0.70, 0.50],
            ],
            dtype=np.float32,
        )

        assigned, details = match_jd_cv_chunks(jd_chunks, cv_chunks, sim_matrix)

        self.assertEqual(len(assigned), 3)
        self.assertEqual(len(details), 3)
        self.assertEqual([d["cv_index"] for d in details], [1, 0, 2])
        self.assertAlmostEqual(assigned[0], 0.90, places=5)
        self.assertAlmostEqual(assigned[1], 0.80, places=5)
        self.assertAlmostEqual(assigned[2], 0.70, places=5)

    def test_2_cv_chunk_reuse_allowed(self):
        jd_chunks = self._make_jd_chunks(4)
        cv_chunks = self._make_cv_chunks(3)
        sim_matrix = np.array(
            [
                [0.95, 0.60, 0.10],
                [0.90, 0.50, 0.40],
                [0.85, 0.20, 0.30],
                [0.20, 0.10, 0.80],
            ],
            dtype=np.float32,
        )

        assigned, details = match_jd_cv_chunks(jd_chunks, cv_chunks, sim_matrix)
        ev = compute_evidence_summary(assigned, jd_chunks, details)

        self.assertEqual([d["cv_index"] for d in details], [0, 0, 0, 2])
        self.assertEqual(ev["total_best_match_records"], 4)
        self.assertEqual(ev["unique_cv_chunks_used"], 2)
        self.assertEqual(ev["cv_chunk_usage_counts"], {0: 3, 2: 1})
        self.assertAlmostEqual(ev["cv_chunk_reuse_rate"], 0.5, places=5)

    def test_3_all_jd_chunks_participate(self):
        jd_chunks = self._make_jd_chunks(5)
        cv_chunks = self._make_cv_chunks(3)
        sim_matrix = np.array(
            [
                [0.90, 0.10, 0.20],
                [0.20, 0.80, 0.15],
                [0.40, 0.20, 0.30],
                [0.10, 0.30, 0.20],
                [0.15, 0.20, 0.10],
            ],
            dtype=np.float32,
        )

        assigned, details = match_jd_cv_chunks(jd_chunks, cv_chunks, sim_matrix)
        self.assertEqual(len(assigned), 5)
        self.assertEqual(len(details), 5)

    def test_4_no_similarity_threshold(self):
        jd_chunks = self._make_jd_chunks(2)
        cv_chunks = self._make_cv_chunks(2)
        sim_matrix = np.array(
            [
                [0.90, 0.10],
                [0.20, 0.05],
            ],
            dtype=np.float32,
        )

        assigned, details = match_jd_cv_chunks(jd_chunks, cv_chunks, sim_matrix)
        score = calculate_job_score(assigned)["job_score"]

        self.assertEqual(len(details), 2)
        self.assertAlmostEqual(details[1]["similarity"], 0.20, places=5)
        self.assertAlmostEqual(score, 0.55, places=5)

    def test_5_mean_of_all_best_scores(self):
        scores = [0.90, 0.80, 0.40, 0.30, 0.20]
        jd_chunks = self._make_jd_chunks(5)
        matched_pairs = [
            {"jd_index": i, "cv_index": i % 2, "similarity": s}
            for i, s in enumerate(scores)
        ]

        score_res = calculate_job_score(scores)
        ev = compute_evidence_summary(scores, jd_chunks, matched_pairs)

        self.assertAlmostEqual(score_res["job_score"], 0.52, places=5)
        self.assertAlmostEqual(ev["overall_score"], 0.52, places=5)
        self.assertAlmostEqual(ev["coverage_045"], 0.40, places=5)
        self.assertAlmostEqual(ev["coverage_055"], 0.40, places=5)
        self.assertAlmostEqual(ev["coverage_065"], 0.40, places=5)

    def test_6_single_chunk_jd(self):
        jd_chunks = self._make_jd_chunks(1)
        cv_chunks = self._make_cv_chunks(3)
        sim_matrix = np.array([[0.30, 0.90, 0.40]], dtype=np.float32)

        assigned, details = match_jd_cv_chunks(jd_chunks, cv_chunks, sim_matrix)
        score = calculate_job_score(assigned)["job_score"]
        ev = compute_evidence_summary(assigned, jd_chunks, details)

        self.assertAlmostEqual(score, 0.90, places=5)
        self.assertAlmostEqual(ev["overall_score"], 0.90, places=5)
        self.assertEqual(ev["evidence_status"], "SINGLE_CHUNK_LOW_EVIDENCE")
        self.assertIsNotNone(ev["evidence_warning"])

    def test_7_no_core_chunks(self):
        ev = compute_evidence_summary([], [], [])
        self.assertEqual(ev["evidence_status"], "SKIPPED_NO_CORE_CHUNKS")
        self.assertEqual(ev["total_core_chunks"], 0)
        self.assertEqual(ev["overall_score"], 0.0)

    def test_8_empty_cv_chunks(self):
        jd_chunks = self._make_jd_chunks(3)
        assigned, details = match_jd_cv_chunks(
            jd_chunks, [], np.empty((3, 0), dtype=np.float32)
        )
        self.assertEqual(assigned, [])
        self.assertEqual(details, [])
        self.assertEqual(calculate_job_score(assigned)["job_score"], 0.0)

    def test_9_frontend_details_and_evidence_summary(self):
        main_js = (ROOT_DIR / "public" / "main.js").read_text(encoding="utf-8")
        style_css = (ROOT_DIR / "public" / "style.css").read_text(encoding="utf-8")

        self.assertNotIn("slice(0, 3)", main_js)
        self.assertIsNone(re.search(r"slice\s*\(\s*0\s*,\s*3\s*\)", main_js))
        self.assertIn("Overall Matching Score:", main_js)
        self.assertIn("job._details", main_js)
        self.assertIn("SINGLE_CHUNK_LOW_EVIDENCE", main_js)
        self.assertIn("LOW EVIDENCE:", main_js)
        self.assertNotIn("Coverage", main_js)
        self.assertNotIn("Unique CV Chunks Used", main_js)
        self.assertNotIn("Best Match Status", main_js)
        self.assertIn("<th>JD</th>", main_js)
        self.assertIn("<th>Category</th>", main_js)
        self.assertIn("<th>Similarity</th>", main_js)
        self.assertIn("<th>JD Chunk</th>", main_js)
        self.assertIn("<th>Best Matched CV Chunk</th>", main_js)
        self.assertIn("<th>CV</th>", main_js)
        self.assertNotIn("-webkit-line-clamp", style_css)

    def test_10_no_hungarian_algorithm_in_matching_flow(self):
        scorer_src = inspect.getsource(chunk_job_scorer)
        service_src = inspect.getsource(matching_service)

        self.assertNotIn("linear_sum_assignment", scorer_src)
        self.assertNotIn("linear_sum_assignment", service_src)
        self.assertNotIn("scipy", scorer_src)
        self.assertNotIn("scipy", service_src)


if __name__ == "__main__":
    unittest.main()

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.app import app


class TestJobsAndHealthAPI(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_endpoint(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "healthy")
        self.assertIn("timestamp", body)
        self.assertIn("version", body)

    def test_get_jobs_success(self):
        fake_jobs = [
            {
                "id": 1,
                "title": "Python Developer",
                "company": "Acme",
                "location": "Remote",
                "url": "https://example.com/1",
                "experience": "2 years",
                "status": "active",
            }
        ]
        with (
            patch("src.models.repositories.job_repository.count_jobs", return_value=1),
            patch("src.models.repositories.job_repository.get_all_jobs", return_value=fake_jobs),
        ):
            res = self.client.get("/api/jobs?page=1&limit=9&status=active")

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["count"], 1)
        self.assertEqual(body["data"][0]["title"], "Python Developer")

    def test_get_jobs_empty(self):
        with (
            patch("src.models.repositories.job_repository.count_jobs", return_value=0),
            patch("src.models.repositories.job_repository.get_all_jobs", return_value=[]),
        ):
            res = self.client.get("/api/jobs?page=1&limit=9")

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["total"], 0)
        self.assertEqual(body["total_pages"], 1)
        self.assertEqual(body["data"], [])


if __name__ == "__main__":
    unittest.main()

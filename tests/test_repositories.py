import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from src.models.repositories import chunk_repository, job_repository


class TestRepositories(unittest.TestCase):
    def _mock_db_context(self, cursor_mock):
        conn_mock = MagicMock()
        conn_mock.cursor.return_value.__enter__.return_value = cursor_mock
        conn_mock.cursor.return_value.__exit__.return_value = False

        @contextmanager
        def _ctx():
            yield conn_mock

        return _ctx

    def test_count_jobs_success(self):
        cur = MagicMock()
        cur.fetchone.return_value = {"c": 42}
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cur
        conn.cursor.return_value.__exit__.return_value = False
        with (
            patch("src.models.repositories.job_repository.get_connection", return_value=conn),
            patch("src.models.repositories.job_repository.release_connection") as mock_release,
        ):
            cnt = job_repository.count_jobs(status_filter="active")
        self.assertEqual(cnt, 42)
        cur.execute.assert_called_once()
        mock_release.assert_called_once_with(conn)

    def test_get_all_jobs_empty(self):
        cur = MagicMock()
        cur.fetchall.return_value = []
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cur
        conn.cursor.return_value.__exit__.return_value = False
        with (
            patch("src.models.repositories.job_repository.get_connection", return_value=conn),
            patch("src.models.repositories.job_repository.release_connection") as mock_release,
        ):
            jobs = job_repository.get_all_jobs(status_filter="active", limit=10, offset=0)
        self.assertEqual(jobs, [])
        mock_release.assert_called_once_with(conn)

    def test_get_chunks_for_jobs_empty_ids(self):
        res = chunk_repository.get_chunks_for_jobs([])
        self.assertEqual(res, {})

    def test_database_exception_propagates_cleanly(self):
        cur = MagicMock()
        cur.execute.side_effect = RuntimeError("DB connection lost")
        with patch("src.models.repositories.job_repository.get_db_context", self._mock_db_context(cur)):
            with self.assertRaises(RuntimeError):
                job_repository.count_jobs()


if __name__ == "__main__":
    unittest.main()

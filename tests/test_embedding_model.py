import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from src.config import settings
from src.services.embeddings import embedding_model


class TestEmbeddingModel(unittest.TestCase):
    def setUp(self):
        embedding_model._model_instance = None
        embedding_model._loaded_model_name = None

    def tearDown(self):
        embedding_model._model_instance = None
        embedding_model._loaded_model_name = None

    def test_1_model_configuration(self):
        self.assertEqual(settings.MODEL_NAME, "all-MiniLM-L6-v2")
        self.assertEqual(settings.VECTOR_DIM, 384)

    def test_2_single_text_embedding(self):
        fake_vec = np.ones((1, 384), dtype=np.float32) / np.sqrt(384)
        mock_st = MagicMock()
        mock_st.encode.return_value = fake_vec

        with patch("src.services.embeddings.embedding_model.SentenceTransformer", return_value=mock_st):
            emb = embedding_model.encode_texts(["Python FastAPI developer"])

        self.assertEqual(emb.shape, (1, 384))
        self.assertEqual(emb.dtype, np.float32)
        self.assertFalse(np.isnan(emb).any())
        self.assertFalse(np.isinf(emb).any())

    def test_3_multiple_text_embeddings(self):
        fake_vecs = np.zeros((3, 384), dtype=np.float32)
        fake_vecs[0, 0] = 1.0
        fake_vecs[1, 1] = 1.0
        fake_vecs[2, 2] = 1.0
        mock_st = MagicMock()
        mock_st.encode.return_value = fake_vecs

        with patch("src.services.embeddings.embedding_model.SentenceTransformer", return_value=mock_st):
            emb = embedding_model.encode_texts(["text 1", "text 2", "text 3"])

        self.assertEqual(emb.shape, (3, 384))
        self.assertEqual(float(emb[0, 0]), 1.0)
        self.assertEqual(float(emb[1, 1]), 1.0)
        self.assertEqual(float(emb[2, 2]), 1.0)

    def test_4_empty_input(self):
        emb = embedding_model.encode_texts([])
        self.assertEqual(emb.shape, (0, 384))
        self.assertEqual(emb.dtype, np.float32)

    def test_5_whitespace_only_input(self):
        fake_vecs = np.zeros((2, 384), dtype=np.float32)
        mock_st = MagicMock()
        mock_st.encode.return_value = fake_vecs

        with patch("src.services.embeddings.embedding_model.SentenceTransformer", return_value=mock_st):
            emb = embedding_model.encode_texts(["   ", ""])
        self.assertEqual(emb.shape, (2, 384))

    def test_6_model_loading_failure(self):
        with patch(
            "src.services.embeddings.embedding_model.SentenceTransformer",
            side_effect=RuntimeError("Model download failed"),
        ):
            with self.assertRaises(RuntimeError):
                embedding_model.get_embedding_model()

    def test_7_embedding_normalization_passed_to_model(self):
        fake_vec = np.ones((1, 384), dtype=np.float32) / np.sqrt(384)
        mock_st = MagicMock()
        mock_st.encode.return_value = fake_vec

        with patch("src.services.embeddings.embedding_model.SentenceTransformer", return_value=mock_st):
            emb = embedding_model.encode_texts(["hello"], normalize_embeddings=True)

        mock_st.encode.assert_called_once()
        _, kwargs = mock_st.encode.call_args
        self.assertTrue(kwargs.get("normalize_embeddings"))
        self.assertAlmostEqual(float(np.linalg.norm(emb[0])), 1.0, places=5)


if __name__ == "__main__":
    unittest.main()

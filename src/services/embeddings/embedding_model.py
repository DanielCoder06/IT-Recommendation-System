"""Quản lý SentenceTransformer và thống nhất embedding encoder."""

import logging
import threading
from collections.abc import Sequence

import numpy as np
from sentence_transformers import SentenceTransformer

from src.config import settings

logger = logging.getLogger(__name__)

_model_instance: SentenceTransformer | None = None
_loaded_model_name: str | None = None
_model_lock = threading.Lock()


def get_embedding_model(
    model_name: str | None = None,
) -> SentenceTransformer:
    """Load model một lần duy nhất."""

    global _model_instance, _loaded_model_name

    name = model_name or settings.MODEL_NAME

    with _model_lock:
        if _model_instance is None:
            logger.info("Đang load embedding model: %s", name)

            _model_instance = SentenceTransformer(name)
            _loaded_model_name = name

            logger.info("Model đã load thành công: %s", name)

        elif _loaded_model_name != name:
            raise ValueError(
                f"Model đang được load là {_loaded_model_name}, "
                f"không thể sử dụng thêm model {name} "
                "trong cùng process."
            )

    return _model_instance


def encode_texts(
    texts: Sequence[str],
    *,
    normalize_embeddings: bool = True,
    show_progress_bar: bool = False,
) -> np.ndarray:
    """
    Chuyển danh sách văn bản thành embedding.

    Output luôn có shape:
    (số lượng văn bản, VECTOR_DIM)
    """

    clean_texts = [
        str(text or "")
        for text in texts
    ]

    if not clean_texts:
        return np.empty(
            (0, settings.VECTOR_DIM),
            dtype=np.float32,
        )

    model = get_embedding_model()

    embeddings = model.encode(
        clean_texts,
        normalize_embeddings=normalize_embeddings,
        show_progress_bar=show_progress_bar,
        convert_to_numpy=True,
    )

    embeddings = np.asarray(
        embeddings,
        dtype=np.float32,
    )

    if embeddings.ndim == 1:
        embeddings = embeddings.reshape(1, -1)

    if embeddings.shape != (
        len(clean_texts),
        settings.VECTOR_DIM,
    ):
        raise ValueError(
            f"Embedding dimension không hợp lệ: "
            f"{embeddings.shape}; "
            f"mong đợi ({len(clean_texts)}, {settings.VECTOR_DIM})."
        )

    return embeddings
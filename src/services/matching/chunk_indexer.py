import logging
import numpy as np

from src.config import settings

from src.services.processing.jd_chunker import chunk_jd_text
from src.services.embeddings.embedding_model import encode_texts
from src.models.repositories.chunk_repository import (
    hash_description,
    get_job_description_hash,
    save_job_chunks,
    get_chunks_for_jobs,
)


logger = logging.getLogger(__name__)

# Cache embedding của JD theo job_id
_RAM_EMBEDDING_CACHE: dict[int, list[dict]] = {}


def invalidate_ram_cache(job_id: int | None = None) -> None:
    """
    Xóa cache của một job hoặc toàn bộ cache.
    """
    if job_id is None:
        _RAM_EMBEDDING_CACHE.clear()
        logger.info("Đã xóa toàn bộ JD embedding cache.")
    else:
        _RAM_EMBEDDING_CACHE.pop(job_id, None)


def index_job_chunks(
    job_id: int,
    description: str,
    force: bool = False,
) -> bool:
    """
    Chunk JD, sinh embedding và lưu PostgreSQL.

    Nếu description thay đổi:
    - Xóa chunks cũ.
    - Tạo chunks mới.
    - Cập nhật embedding.
    - Đồng bộ RAM cache.

    Nếu không có nội dung phù hợp:
    - Lưu sentinel SKIPPED để ghi nhận hash.
    - Không sử dụng embedding giả trong Matching.
    """

    description = description or ""
    desc_hash = hash_description(description)

    # Kiểm tra nội dung đã được index chưa
    if not force:
        existing_hash = get_job_description_hash(job_id)

        if existing_hash == desc_hash:
            return False

    # Không xử lý nội dung rỗng
    if description.strip():
        chunks_dict = chunk_jd_text(
            description,
            max_words=settings.JD_WORDS_PER_CHUNK,
        )
    else:
        chunks_dict = []

    # Chỉ giữ Requirements và Responsibilities
    valid_categories = (
        "REQUIREMENT",
        "RESPONSIBILITY",
    )

    filtered_chunks = [
        chunk
        for chunk in chunks_dict
        if chunk.get("category") in valid_categories
        and chunk.get("text", "").strip()
    ]

    # Không có chunk phù hợp
    if not filtered_chunks:
        skip_chunks = [{
            "text": "No matching JD sections available",
            "category": "SKIPPED",
        }]

        skip_embeddings = np.zeros(
            (1, settings.VECTOR_DIM),
            dtype=np.float32,
        )

        save_job_chunks(
            job_id=job_id,
            chunks=skip_chunks,
            embeddings=skip_embeddings,
            description_hash=desc_hash,
        )

        invalidate_ram_cache(job_id)
        _RAM_EMBEDDING_CACHE[job_id] = []

        logger.info(
            "Job %d không có chunk phù hợp để Matching.",
            job_id,
        )

        return False

    # Sinh embedding
    chunk_texts = [
        chunk["text"]
        for chunk in filtered_chunks
    ]

    embeddings = np.asarray(
        encode_texts(chunk_texts),
        dtype=np.float32,
    )

    expected_shape = (
        len(filtered_chunks),
        settings.VECTOR_DIM,
    )

    if embeddings.shape != expected_shape:
        raise ValueError(
            f"Embedding shape không hợp lệ: "
            f"{embeddings.shape}, mong đợi {expected_shape}."
        )

    # Lưu database
    save_job_chunks(
        job_id=job_id,
        chunks=filtered_chunks,
        embeddings=embeddings,
        description_hash=desc_hash,
    )

    # Đồng bộ RAM cache
    invalidate_ram_cache(job_id)

    _RAM_EMBEDDING_CACHE[job_id] = [
        {
            "chunk_index": idx,
            "category": chunk["category"],
            "text": chunk["text"],
            "embedding": embeddings[idx],
            "description_hash": desc_hash,
        }
        for idx, chunk in enumerate(filtered_chunks)
    ]

    logger.info(
        "Đã index job %d: %d chunks.",
        job_id,
        len(filtered_chunks),
    )

    return True


def get_jd_embeddings_for_jobs(
    jobs: list[dict],
) -> dict[int, list[dict]]:
    """
    Lấy embedding của các job.

    Ưu tiên RAM cache.
    Nếu cache chưa có:
    - Đọc chunks từ database.
    - Kiểm tra description_hash.
    - Index lại nếu dữ liệu không đồng bộ.
    """

    jobs_by_id = {
        job["id"]: job
        for job in jobs
        if job.get("id") is not None
    }

    job_ids = list(jobs_by_id.keys())

    missing_ids = [
        job_id
        for job_id in job_ids
        if job_id not in _RAM_EMBEDDING_CACHE
    ]

    if missing_ids:

        db_chunks_map = get_chunks_for_jobs(
            missing_ids,
            categories=(
                "REQUIREMENT",
                "RESPONSIBILITY",
            ),
        )

        for job_id in missing_ids:

            job = jobs_by_id[job_id]
            description = job.get("description") or ""

            chunks = db_chunks_map.get(job_id, [])

            expected_hash = hash_description(description)

            # Kiểm tra hash của chunks đã lưu
            if chunks:
                stored_hashes = {
                    chunk.get("description_hash")
                    for chunk in chunks
                }

                needs_reindex = stored_hashes != {expected_hash}

            else:
                stored_hash = get_job_description_hash(job_id)

                needs_reindex = stored_hash != expected_hash

            # Dữ liệu không tồn tại hoặc đã cũ
            if needs_reindex:

                index_job_chunks(
                    job_id,
                    description,
                )

                chunks = get_chunks_for_jobs(
                    [job_id],
                    categories=(
                        "REQUIREMENT",
                        "RESPONSIBILITY",
                    ),
                ).get(job_id, [])

            _RAM_EMBEDDING_CACHE[job_id] = chunks

    return {
        job_id: _RAM_EMBEDDING_CACHE.get(job_id, [])
        for job_id in job_ids
    }
import numpy as np


def match_jd_cv_chunks(
    jd_chunks: list[dict],
    cv_chunks_text: list[str],
    sim_matrix: np.ndarray,
) -> tuple[list[float], list[dict]]:
    """
    Independent Best-Match Chunk Matching:
    Mỗi JD chunk độc lập chọn CV chunk có Cosine Similarity cao nhất.
    Một CV chunk được phép ghép với nhiều JD chunks và không áp dụng threshold.
    Trả về (best_similarities cho toàn bộ JD chunks, danh sách Matching Details theo thứ tự JD).
    """
    n_jd = len(jd_chunks)
    n_cv = len(cv_chunks_text)
    if n_jd == 0 or n_cv == 0 or sim_matrix.size == 0:
        return [], []

    best_cv_indices = np.argmax(sim_matrix, axis=1)
    best_similarities = np.max(sim_matrix, axis=1)

    assigned_similarities = [float(sim) for sim in best_similarities]
    matched_pairs = [
        {
            "jd_index": int(jd_idx),
            "cv_index": int(cv_idx),
            "category": jd_chunks[jd_idx].get("category", ""),
            "similarity": float(best_similarities[jd_idx]),
            "jd_text": jd_chunks[jd_idx]["text"],
            "cv_text": cv_chunks_text[int(cv_idx)],
            "best_match_status": "MATCHED",
        }
        for jd_idx, cv_idx in enumerate(best_cv_indices)
    ]

    return assigned_similarities, matched_pairs


def compute_evidence_summary(
    assigned_similarities: list[float],
    jd_chunks: list[dict],
    matched_pairs: list[dict],
) -> dict:
    """
    Tính các chỉ số Evidence Coverage, Evidence Sufficiency và thống kê tái sử dụng CV chunks.
    Chỉ dùng để quan sát và đánh giá độ đầy đủ bằng chứng; không thay đổi Overall Score.
    """
    total_core = len(jd_chunks)
    req_count = sum(1 for c in jd_chunks if c.get("category") == "REQUIREMENT")
    resp_count = sum(1 for c in jd_chunks if c.get("category") == "RESPONSIBILITY")

    if total_core == 0:
        return {
            "total_core_chunks": 0,
            "requirement_chunks": 0,
            "responsibility_chunks": 0,
            "overall_score": 0.0,
            "best_match_mean": 0.0,
            "best_match_median": 0.0,
            "best_match_min": 0.0,
            "best_match_max": 0.0,
            "best_match_std": 0.0,
            "coverage_045": 0.0,
            "coverage_055": 0.0,
            "coverage_065": 0.0,
            "total_best_match_records": 0,
            "unique_cv_chunks_used": 0,
            "cv_chunk_usage_counts": {},
            "cv_chunk_reuse_rate": 0.0,
            "evidence_status": "SKIPPED_NO_CORE_CHUNKS",
            "evidence_warning": None,
        }

    scores = np.asarray(assigned_similarities, dtype=np.float64) if assigned_similarities else np.zeros(0, dtype=np.float64)
    mean_val = float(np.mean(scores)) if scores.size > 0 else 0.0
    median_val = float(np.median(scores)) if scores.size > 0 else 0.0
    min_val = float(np.min(scores)) if scores.size > 0 else 0.0
    max_val = float(np.max(scores)) if scores.size > 0 else 0.0
    std_val = float(np.std(scores)) if scores.size > 0 else 0.0

    cov_045 = float(np.sum(scores >= 0.45) / total_core) if scores.size > 0 else 0.0
    cov_055 = float(np.sum(scores >= 0.55) / total_core) if scores.size > 0 else 0.0
    cov_065 = float(np.sum(scores >= 0.65) / total_core) if scores.size > 0 else 0.0

    usage_counts: dict[int, int] = {}
    for pair in matched_pairs:
        cv_i = int(pair["cv_index"])
        usage_counts[cv_i] = usage_counts.get(cv_i, 0) + 1

    total_records = len(matched_pairs)
    unique_used = len(usage_counts)
    reuse_rate = float((total_records - unique_used) / total_records) if total_records > 0 else 0.0

    if total_core == 1:
        status = "SINGLE_CHUNK_LOW_EVIDENCE"
        warning = (
            "JD chỉ có một chunk hợp lệ. Overall Score hiện tại chỉ phản ánh một nội dung "
            "Matching và chưa đủ bằng chứng để đánh giá toàn bộ yêu cầu tuyển dụng."
        )
    else:
        status = "SUFFICIENT_EVIDENCE"
        warning = None

    return {
        "total_core_chunks": total_core,
        "requirement_chunks": req_count,
        "responsibility_chunks": resp_count,
        "overall_score": mean_val,
        "best_match_mean": mean_val,
        "best_match_median": median_val,
        "best_match_min": min_val,
        "best_match_max": max_val,
        "best_match_std": std_val,
        "coverage_045": cov_045,
        "coverage_055": cov_055,
        "coverage_065": cov_065,
        "total_best_match_records": total_records,
        "unique_cv_chunks_used": unique_used,
        "cv_chunk_usage_counts": usage_counts,
        "cv_chunk_reuse_rate": reuse_rate,
        "evidence_status": status,
        "evidence_warning": warning,
    }


def calculate_job_score(
    assigned_similarities: list[float],
) -> dict:
    """
    Tính điểm phù hợp giữa JD và CV trên toàn bộ JD chunks.
    Công thức: Job Score = Sum(Best Similarities) / Total JD Chunks.
    Trả về 0.0 khi danh sách rỗng.
    """
    if not assigned_similarities:
        return {
            "job_score": 0.0,
            "quality": 0.0,
            "chunk_scores": [],
        }

    scores = [float(s) for s in assigned_similarities]
    job_score = float(np.mean(scores))

    return {
        "job_score": job_score,
        "quality": job_score,
        "chunk_scores": scores,
    }
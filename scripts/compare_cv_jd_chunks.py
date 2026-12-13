
"""
CV - JD Chunk Matching Inspector

Flow:
1. Extract CV sections and chunks.
2. Extract JD sections and chunks.
3. Match each JD chunk with its best CV chunk.
4. Calculate Top-K job score.
5. Display only the Top 3 matched pairs with full content.

Run:
    python scripts/compare_cv_jd_chunks.py
"""

import sys
from pathlib import Path

import numpy as np

# ============================================================
# 1. CONFIGURATION
# ============================================================

ROOT_DIR = Path(__file__).resolve().parents[1]

# CV cần kiểm tra
CV_PDF_PATH = (
    ROOT_DIR
    / "data"
    / "CV_Test"
    / "Sunrock_AI_Assisted_85.pdf"
)

# ID công việc trong PostgreSQL
JOB_ID = 28

# Chỉ sử dụng hai category cốt lõi của Matching
JD_CORE_CATEGORIES = {
    "REQUIREMENT",
    "RESPONSIBILITY",
}

# Số cặp Matching cần hiển thị chi tiết
TOP_N = 3


# ============================================================
# 2. PROJECT IMPORTS
# ============================================================

sys.path.insert(0, str(ROOT_DIR))

from src.config import settings

from src.models.repositories.connection import (
    init_database,
    get_db_context,
)

from src.services.processing.cv_structure import (
    read_pdf_lines,
    split_sections,
)

from src.services.processing.cv_chunker import (
    structure_chunk,
    MATCHING_SECTIONS,
)

from src.services.processing.semantic_chunker import (
    SemanticChunker,
)

from src.services.processing.jd_parser import (
    split_jd_units,
)

from src.services.processing.jd_chunker import (
    chunk_jd_text,
)

from src.services.embeddings.embedding_model import (
    encode_texts,
)

from src.services.matching.chunk_job_scorer import (
    calculate_job_score,
)


# ============================================================
# 3. UTILITIES
# ============================================================

def print_separator(char="=", length=100):
    print(char * length)


def print_header(title):
    print()
    print_separator()
    print(title)
    print_separator()


def print_content(title, content):
    """
    Hiển thị nguyên vẹn nội dung.
    Không cắt ngắn, không truncate, không thay đổi chunk.
    """
    print(f"\n{title}")
    print("-" * 100)
    print(content if content else "[EMPTY]")


def get_score_top_k():
    """
    Hỗ trợ cả tên cấu hình cũ và mới.
    """
    return getattr(
        settings,
        "SCORE_TOP_K_CORE_CHUNKS",
        getattr(settings, "SCORE_TOP_K_REQS", 3),
    )


# ============================================================
# 4. LOAD JOB FROM DATABASE
# ============================================================

def get_job_by_id(job_id: int) -> dict:

    with get_db_context() as conn:
        with conn.cursor() as cur:

            cur.execute(
                """
                SELECT
                    id,
                    title,
                    company,
                    location,
                    description,
                    job_url,
                    status
                FROM jobs
                WHERE id = %s;
                """,
                (job_id,),
            )

            job = cur.fetchone()

            if job is None:
                raise ValueError(
                    f"Không tìm thấy Job ID: {job_id}"
                )

            return dict(job)


# ============================================================
# 5. CV EXTRACTION
# ============================================================

def extract_cv(pdf_path: Path):
    """
    CV:
        PDF
         -> Lines
         -> Sections
         -> Structured Chunks
         -> Semantic Chunks
    """

    print_header("STEP 1 - CV EXTRACTION")

    if not pdf_path.exists():
        raise FileNotFoundError(
            f"Không tìm thấy CV: {pdf_path}"
        )

    # 1. Read PDF
    lines = read_pdf_lines(pdf_path)

    # 2. Split sections
    sections = split_sections(lines)

    if not sections:
        raise ValueError(
            "Không nhận diện được Section trong CV."
        )

    print(f"CV File       : {pdf_path.name}")
    print(f"Total Lines   : {len(lines)}")
    print(f"Total Sections: {len(sections)}")

    # 3. Display all detected CV sections
    print_header("1.1 - DETECTED CV SECTIONS")

    for index, section in enumerate(sections, start=1):

        section_text = "\n".join(
            line.text for line in section.lines
        )

        print_content(
            f"SECTION #{index} | {section.name} | {section.title}",
            section_text,
        )

    # 4. Create structured chunks
    structured_chunks = structure_chunk(sections)

    matching_sections = [
        section
        for section in structured_chunks
        if section.section in MATCHING_SECTIONS
    ]

    if not matching_sections:
        raise ValueError(
            "CV không có Section phù hợp để Matching."
        )

    print_header("1.2 - CV STRUCTURED SECTIONS")

    for index, section in enumerate(matching_sections, start=1):

        print_content(
            f"STRUCTURED SECTION #{index} | "
            f"{section.section} | {section.header}",
            section.text,
        )

    # 5. Semantic chunking
    semantic_chunker = SemanticChunker(
        embed_fn=encode_texts,
        breakpoint_percentile=settings.BREAKPOINT_PERCENTILE,
        min_distance=settings.MIN_DISTANCE,
        min_chars=settings.MIN_CHARS,
        max_chars=settings.MAX_CHARS,
        window=settings.WINDOW,
    )

    cv_chunks = []

    for section in matching_sections:

        sub_chunks = semantic_chunker.chunk_text(
            section.text,
            header=section.header,
        )

        for chunk_text in sub_chunks:

            cv_chunks.append({
                "index": len(cv_chunks),
                "section": section.section,
                "header": section.header,
                "text": chunk_text,
            })

    if not cv_chunks:
        raise ValueError(
            "Không tạo được CV chunks."
        )

    # 6. Display CV chunks
    print_header("1.3 - FINAL CV CHUNKS")

    print(f"Total CV Chunks: {len(cv_chunks)}")

    for chunk in cv_chunks:

        print_content(
            f"CV CHUNK #{chunk['index']} "
            f"| SECTION: {chunk['section']} "
            f"| HEADER: {chunk['header']}",
            chunk["text"],
        )

    return cv_chunks


# ============================================================
# 6. JD EXTRACTION
# ============================================================

def extract_jd(job: dict):
    """
    JD:
        Description
         -> Parsed Sections / Units
         -> Classified Categories
         -> JD Chunks
    """

    print_header("STEP 2 - JD EXTRACTION")

    description = job.get("description") or ""

    if not description.strip():
        raise ValueError(
            "JD description đang rỗng."
        )

    print(f"Job ID : {job['id']}")
    print(f"Title  : {job['title']}")
    print(f"Company: {job['company']}")
    print(f"Status : {job['status']}")

    # 1. Parse JD units
    units = split_jd_units(description)

    if not units:
        raise ValueError(
            "Không trích xuất được nội dung JD."
        )

    # 2. Group units into sections
    jd_sections = []

    current_section = {
        "heading": "INTRODUCTION / GENERAL",
        "category": "GENERAL",
        "content": [],
    }

    for unit in units:

        if unit.is_heading:

            if current_section["content"]:
                jd_sections.append(current_section)

            current_section = {
                "heading": unit.text,
                "category": unit.category,
                "content": [],
            }

        else:
            current_section["content"].append(unit.text)

    if current_section["content"]:
        jd_sections.append(current_section)

    # 3. Display JD sections
    print_header("2.1 - DETECTED JD SECTIONS")

    print(f"Total Parsed Units: {len(units)}")
    print(f"Total JD Sections : {len(jd_sections)}")

    for index, section in enumerate(jd_sections, start=1):

        section_text = "\n".join(section["content"])

        print_content(
            f"JD SECTION #{index} "
            f"| {section['category']} "
            f"| {section['heading']}",
            section_text,
        )

    # 4. Chunk JD using project chunker
    raw_chunks = chunk_jd_text(
        description,
        max_words=settings.JD_WORDS_PER_CHUNK,
        breakpoint_percentile=settings.BREAKPOINT_PERCENTILE,
        min_distance=settings.MIN_DISTANCE,
    )

    # 5. Keep core JD categories
    jd_chunks = []

    for chunk in raw_chunks:

        category = chunk.get("category", "GENERAL")

        if category not in JD_CORE_CATEGORIES:
            continue

        text = chunk.get("text", "")

        if not text.strip():
            continue

        jd_chunks.append({
            "index": len(jd_chunks),
            "category": category,
            "text": text,
        })

    if not jd_chunks:
        categories = sorted({
            chunk.get("category", "GENERAL")
            for chunk in raw_chunks
        })

        raise ValueError(
            "Không tìm thấy JD chunk thuộc REQUIREMENT "
            "hoặc RESPONSIBILITY.\n"
            f"Categories found: {categories}"
        )

    # 6. Display final JD chunks
    print_header("2.2 - FINAL JD CHUNKS")

    print(f"Total JD Chunks: {len(jd_chunks)}")

    for chunk in jd_chunks:

        print_content(
            f"JD CHUNK #{chunk['index']} "
            f"| CATEGORY: {chunk['category']}",
            chunk["text"],
        )

    return jd_chunks


# ============================================================
# 7. GENERATE EMBEDDINGS
# ============================================================

def generate_embeddings(cv_chunks, jd_chunks):

    print_header("STEP 3 - GENERATE EMBEDDINGS")

    cv_texts = [
        chunk["text"]
        for chunk in cv_chunks
    ]

    jd_texts = [
        chunk["text"]
        for chunk in jd_chunks
    ]

    cv_embeddings = encode_texts(cv_texts)
    jd_embeddings = encode_texts(jd_texts)

    expected_dim = settings.VECTOR_DIM

    if cv_embeddings.shape != (
        len(cv_chunks),
        expected_dim,
    ):
        raise ValueError(
            f"CV embedding shape sai: {cv_embeddings.shape}"
        )

    if jd_embeddings.shape != (
        len(jd_chunks),
        expected_dim,
    ):
        raise ValueError(
            f"JD embedding shape sai: {jd_embeddings.shape}"
        )

    print(f"CV Embeddings: {cv_embeddings.shape}")
    print(f"JD Embeddings: {jd_embeddings.shape}")
    print(f"Vector Dimension: {expected_dim}")

    return cv_embeddings, jd_embeddings


# ============================================================
# 8. MATCHING
# ============================================================

def match_chunks(
    cv_chunks,
    jd_chunks,
    cv_embeddings,
    jd_embeddings,
):
    """
    Giữ nguyên logic Matching hiện tại:

    - Mỗi JD chunk tìm CV chunk có similarity cao nhất.
    - Sắp xếp tất cả best matches theo similarity.
    - Chỉ lấy Top 3 để hiển thị chi tiết.
    """

    print_header("STEP 4 - CHUNK MATCHING")

    # Matrix: (number of JD chunks, number of CV chunks)
    similarity_matrix = np.dot(
        jd_embeddings,
        cv_embeddings.T,
    )

    matches = []

    for jd_index, jd_chunk in enumerate(jd_chunks):

        # Best CV chunk for this JD chunk
        best_cv_index = int(
            np.argmax(similarity_matrix[jd_index])
        )

        best_similarity = float(
            similarity_matrix[jd_index, best_cv_index]
        )

        matches.append({
            "jd_index": jd_index,
            "cv_index": best_cv_index,
            "category": jd_chunk["category"],
            "similarity": best_similarity,
            "jd_text": jd_chunk["text"],
            "cv_text": cv_chunks[best_cv_index]["text"],
            "cv_section": cv_chunks[best_cv_index]["section"],
        })

    # Highest similarity first
    matches.sort(
        key=lambda item: item["similarity"],
        reverse=True,
    )

    print(f"JD Chunks Evaluated : {len(jd_chunks)}")
    print(f"CV Chunks Evaluated : {len(cv_chunks)}")
    print(f"Matched Pairs       : {len(matches)}")
    print(f"Pairs To Inspect    : {min(TOP_N, len(matches))}")

    return matches


# ============================================================
# 9. CALCULATE SCORE
# ============================================================

def calculate_score(matches):

    print_header("STEP 5 - MATCHING SCORE")

    if not matches:
        raise ValueError(
            "Không có cặp Matching nào để tính điểm."
        )

    top_k = get_score_top_k()

    # Same scoring logic as matching_service.py
    score_result = calculate_job_score(
        matches=[
            {
                "similarity": match["similarity"]
            }
            for match in matches
        ],
        top_k=top_k,
    )

    score = score_result["job_score"]
    quality = score_result["quality"]

    print(f"Job ID              : {JOB_ID}")
    print(f"Total JD Chunks     : {len(matches)}")
    print(f"Configured Score K  : {top_k}")

    print_separator("-")

    print(
        f"FINAL SCORE         : "
        f"{score:.6f} ({score * 100:.2f}%)"
    )

    print(
        f"AVERAGE ALL CHUNKS  : "
        f"{quality:.6f} ({quality * 100:.2f}%)"
    )

    print_separator("-")

    print(
        "Công thức: Trung bình similarity của "
        f"{min(len(matches), top_k)} JD chunks cao nhất."
    )

    return score_result


# ============================================================
# 10. DISPLAY TOP 3 FULL MATCH DETAILS
# ============================================================

def display_top_matches(matches):

    print_header(f"STEP 6 - TOP {TOP_N} MATCH DETAILS")

    top_matches = matches[:TOP_N]

    if not top_matches:
        print("Không có Matching details.")
        return

    for rank, match in enumerate(top_matches, start=1):

        print()
        print_separator("-")

        print(
            f"TOP MATCH #{rank} "
            f"| SIMILARITY: {match['similarity']:.6f} "
            f"({match['similarity'] * 100:.2f}%)"
        )

        print(
            f"JD CHUNK #{match['jd_index']} "
            f"| CATEGORY: {match['category']}"
        )

        print_content(
            "JD CONTENT - FULL CHUNK",
            match["jd_text"],
        )

        print(
            f"\nCV CHUNK #{match['cv_index']} "
            f"| SECTION: {match['cv_section']}"
        )

        print_content(
            "CV CONTENT - FULL CHUNK",
            match["cv_text"],
        )

        print_separator("-")


# ============================================================
# 11. MAIN
# ============================================================

def main():

    print_separator()
    print("CV - JD MATCHING INSPECTOR")
    print(f"CV: {CV_PDF_PATH}")
    print(f"JOB ID: {JOB_ID}")
    print_separator()

    # Initialize PostgreSQL
    init_database()

    # Load JD
    job = get_job_by_id(JOB_ID)

    print(f"\nJOB TITLE : {job['title']}")
    print(f"COMPANY   : {job['company']}")

    # STEP 1: Extract CV
    cv_chunks = extract_cv(CV_PDF_PATH)

    # STEP 2: Extract JD
    jd_chunks = extract_jd(job)

    # STEP 3: Generate embeddings
    cv_embeddings, jd_embeddings = generate_embeddings(
        cv_chunks,
        jd_chunks,
    )

    # STEP 4: Match
    matches = match_chunks(
        cv_chunks,
        jd_chunks,
        cv_embeddings,
        jd_embeddings,
    )

    # STEP 5: Score first
    calculate_score(matches)

    # STEP 6: Show details after score
    display_top_matches(matches)

    print_header("COMPLETED")


if __name__ == "__main__":

    try:
        main()

    except Exception as exc:
        print_header("ERROR")
        print(f"{type(exc).__name__}: {exc}")
        raise

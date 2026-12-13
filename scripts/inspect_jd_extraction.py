"""
JD Extraction Quality Inspector

Kiểm tra toàn bộ pipeline trích xuất Job Description:
    Description gốc (PostgreSQL)
     -> Sections (split_jd_units gom theo heading)
     -> Chunks (chunk_jd_text theo cấu hình settings)

Xuất báo cáo chi tiết dạng Markdown để đánh giá chất lượng trích xuất.

Run:
    python scripts/inspect_jd_extraction.py
    python scripts/inspect_jd_extraction.py --job-ids 28 35
    python scripts/inspect_jd_extraction.py --limit 10 --output docs/jd_extraction_report.md
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import settings
from src.models.repositories.connection import (
    get_connection,
    init_database,
    release_connection,
)
from src.services.processing.jd_chunker import chunk_jd_text
from src.services.processing.jd_parser import split_jd_units

CORE_JD_CATEGORIES = {"REQUIREMENT", "RESPONSIBILITY"}
DEFAULT_OUTPUT_MD = ROOT_DIR / "docs" / "jd_extraction_report.md"


def _fence_block(text: str, lang: str = "text") -> str:
    content = text if text else "[EMPTY]"
    fence = "````" if "```" in content else "```"
    return f"{fence}{lang}\n{content}\n{fence}"


def fetch_jobs(job_ids: list[int] | None, limit: int | None) -> list[dict]:
    init_database()
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            if job_ids:
                cur.execute(
                    """
                    SELECT id, title, company, location, status, description
                    FROM jobs
                    WHERE id = ANY(%s)
                    ORDER BY id ASC;
                    """,
                    (job_ids,),
                )
            elif limit is not None and limit > 0:
                cur.execute(
                    """
                    SELECT id, title, company, location, status, description
                    FROM jobs
                    WHERE COALESCE(TRIM(description), '') <> ''
                    ORDER BY id DESC
                    LIMIT %s;
                    """,
                    (limit,),
                )
            else:
                cur.execute(
                    """
                    SELECT id, title, company, location, status, description
                    FROM jobs
                    WHERE COALESCE(TRIM(description), '') <> ''
                    ORDER BY id ASC;
                    """
                )
            return [dict(row) for row in cur.fetchall()]
    finally:
        release_connection(conn)


def group_units_into_sections(units) -> list[dict]:
    """Gom các TextUnit thành từng section theo heading để dễ kiểm tra."""
    sections: list[dict] = []
    current = {
        "heading": "INTRODUCTION / GENERAL",
        "category": "GENERAL",
        "content": [],
    }

    for unit in units:
        if unit.is_heading:
            if current["content"]:
                sections.append(current)
            current = {
                "heading": unit.text,
                "category": unit.category,
                "content": [],
            }
        else:
            current["content"].append(unit.text)

    if current["content"]:
        sections.append(current)

    return sections


def inspect_single_jd(job: dict) -> dict:
    jd_text = (job.get("description") or "").strip()
    if not jd_text:
        return {
            "id": job["id"],
            "title": job.get("title") or "N/A",
            "company": job.get("company") or "N/A",
            "location": job.get("location") or "N/A",
            "status": job.get("status") or "N/A",
            "description": "",
            "sections": [],
            "chunks": [],
            "core_chunks_count": 0,
        }

    units = split_jd_units(jd_text)
    sections = group_units_into_sections(units)
    all_chunks = chunk_jd_text(
        text=jd_text,
        max_words=settings.JD_WORDS_PER_CHUNK,
        breakpoint_percentile=settings.BREAKPOINT_PERCENTILE,
        min_distance=settings.MIN_DISTANCE,
    )
    core_chunks_count = sum(1 for c in all_chunks if c.get("category") in CORE_JD_CATEGORIES)

    return {
        "id": job["id"],
        "title": job.get("title") or "N/A",
        "company": job.get("company") or "N/A",
        "location": job.get("location") or "N/A",
        "status": job.get("status") or "N/A",
        "description": jd_text,
        "sections": sections,
        "chunks": all_chunks,
        "core_chunks_count": core_chunks_count,
    }


def render_jd_markdown(results: list[dict]) -> str:
    md: list[str] = [
        "# Báo Cáo Kiểm Tra Trích Xuất JD",
        "",
        f"- **Thời gian tạo:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **Tổng số JD:** {len(results)}",
        f"- **Cấu hình JD Chunker:** `JD_WORDS_PER_CHUNK={settings.JD_WORDS_PER_CHUNK}`, "
        f"`BREAKPOINT_PERCENTILE={settings.BREAKPOINT_PERCENTILE}`, `MIN_DISTANCE={settings.MIN_DISTANCE}`",
        "",
        "## Tổng quan",
        "",
        "| STT | Job ID | Title | Company | Số Sections | Tổng Chunks | Core Chunks |",
        "|---:|---:|---|---|---:|---:|---:|",
    ]

    for idx, item in enumerate(results, start=1):
        md.append(
            f"| {idx} | {item['id']} | {item['title']} | {item['company']} | "
            f"{len(item['sections'])} | {len(item['chunks'])} | {item['core_chunks_count']} |"
        )

    md.append("")

    for idx, item in enumerate(results, start=1):
        md.append("---")
        md.append("")
        md.append(f"## {idx}. Job #{item['id']} - {item['title']}")
        md.append("")
        md.append(
            f"- **Company:** {item['company']} | **Location:** {item['location']} | **Status:** {item['status']}"
        )
        md.append("")

        # 1. Description gốc
        md.append("### 1. Description gốc")
        md.append("")
        md.append(_fence_block(item["description"]))
        md.append("")

        # 2. Sections
        sections = item["sections"]
        md.append(f"### 2. Tách thành Sections ({len(sections)} sections)")
        md.append("")
        if not sections:
            md.append("_Không tách được section nào._")
            md.append("")
        else:
            for s_idx, sec in enumerate(sections, start=1):
                md.append(
                    f"#### Section {s_idx}: `{sec['category']}` | Heading: `{sec['heading']}`"
                )
                md.append("")
                md.append(_fence_block("\n".join(sec["content"])))
                md.append("")

        # 3. Chunks
        chunks = item["chunks"]
        md.append(
            f"### 3. Tách thành Chunks ({len(chunks)} chunks | Core: {item['core_chunks_count']})"
        )
        md.append("")
        if not chunks:
            md.append("_Không tạo được chunk nào._")
            md.append("")
        else:
            for c_idx, chunk in enumerate(chunks, start=1):
                cat = chunk.get("category", "GENERAL")
                scope = "CORE" if cat in CORE_JD_CATEGORIES else "NON-CORE"
                md.append(f"#### Chunk {c_idx} | Category: `{cat}` | Scope: **{scope}**")
                md.append("")
                md.append(_fence_block(chunk.get("text", "")))
                md.append("")

    return "\n".join(md)


def main():
    parser = argparse.ArgumentParser(description="Inspect JD extraction pipeline and export Markdown report.")
    parser.add_argument(
        "--job-ids",
        type=int,
        nargs="+",
        default=None,
        help="Danh sách Job ID cần kiểm tra trong PostgreSQL.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Số lượng job mới nhất cần lấy khi không truyền --job-ids (mặc định: 10, truyền 0 để lấy tất cả).",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=str(DEFAULT_OUTPUT_MD),
        help="Đường dẫn file báo cáo Markdown đầu ra (mặc định: docs/jd_extraction_report.md).",
    )
    args = parser.parse_args()

    jobs = fetch_jobs(job_ids=args.job_ids, limit=args.limit)
    if not jobs:
        print("Không tìm thấy Job nào trong database.")
        return

    print(f"Đang kiểm tra {len(jobs)} JD...")
    results: list[dict] = []
    for job in jobs:
        data = inspect_single_jd(job)
        results.append(data)
        print(
            f"  [OK] Job #{data['id']} ({data['title']}): {len(data['sections'])} sections | "
            f"{len(data['chunks'])} chunks (core={data['core_chunks_count']})"
        )

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_jd_markdown(results), encoding="utf-8")
    print(f"\nĐã xuất báo cáo Markdown: {output_path}")


if __name__ == "__main__":
    main()

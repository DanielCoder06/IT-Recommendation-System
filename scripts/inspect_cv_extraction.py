"""
CV Extraction Quality Inspector

Kiểm tra toàn bộ pipeline trích xuất CV:
    File CV (.pdf)
     -> Raw Text (extract_text_from_pdf)
     -> Lines (read_pdf_lines)
     -> Sections (split_sections)
     -> Chunks (structure_chunk + SemanticChunker)

Xuất báo cáo chi tiết dạng Markdown để đánh giá chất lượng trích xuất.

Run:
    python scripts/inspect_cv_extraction.py
    python scripts/inspect_cv_extraction.py --input data/CV_Test/sample_cv.pdf
    python scripts/inspect_cv_extraction.py --input data/CV_Test --output docs/cv_extraction_report.md
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import settings
from src.services.processing.cv_chunker import MATCHING_SECTIONS, structure_chunk
from src.services.processing.cv_structure import read_pdf_lines, split_sections
from src.services.processing.cv_text_extractor import extract_text_from_pdf
from src.services.processing.semantic_chunker import SemanticChunker


DEFAULT_INPUT_DIR = ROOT_DIR / "data" / "CV_Test"
DEFAULT_OUTPUT_MD = ROOT_DIR / "docs" / "cv_extraction_report.md"


def _fence_block(text: str, lang: str = "text") -> str:
    content = text if text else "[EMPTY]"
    fence = "````" if "```" in content else "```"
    return f"{fence}{lang}\n{content}\n{fence}"


def _build_chunker() -> SemanticChunker:
    return SemanticChunker(
        breakpoint_percentile=settings.BREAKPOINT_PERCENTILE,
        min_distance=settings.MIN_DISTANCE,
        min_chars=settings.MIN_CHARS,
        max_chars=settings.MAX_CHARS,
        window=settings.WINDOW,
    )


def inspect_single_cv(pdf_path: Path, chunker: SemanticChunker) -> dict:
    """Chạy toàn bộ pipeline trích xuất cho một file CV và trả về dữ liệu có cấu trúc."""
    raw_text = extract_text_from_pdf(pdf_path)
    lines = read_pdf_lines(pdf_path)
    sections = split_sections(lines)
    structured_chunks = structure_chunk(sections)
    kept_structured = [c for c in structured_chunks if c.section in MATCHING_SECTIONS]

    final_chunks: list[dict] = []
    for sc in kept_structured:
        sub_chunks = chunker.chunk_text(sc.text, header=sc.header)
        for text in sub_chunks:
            final_chunks.append({
                "index": len(final_chunks) + 1,
                "section": sc.section,
                "header": sc.header,
                "text": text,
            })

    return {
        "filename": pdf_path.name,
        "path": str(pdf_path),
        "raw_text": raw_text,
        "lines": lines,
        "sections": sections,
        "kept_sections_count": len(kept_structured),
        "chunks": final_chunks,
    }


def render_cv_markdown(results: list[dict]) -> str:
    """Render kết quả trích xuất danh sách CV thành báo cáo Markdown."""
    md: list[str] = [
        "# Báo Cáo Kiểm Tra Trích Xuất CV",
        "",
        f"- **Thời gian tạo:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **Tổng số CV:** {len(results)}",
        f"- **Cấu hình SemanticChunker:** `breakpoint_percentile={settings.BREAKPOINT_PERCENTILE}`, "
        f"`min_distance={settings.MIN_DISTANCE}`, `min_chars={settings.MIN_CHARS}`, "
        f"`max_chars={settings.MAX_CHARS}`, `window={settings.WINDOW}`",
        "",
        "## Tổng quan",
        "",
        "| STT | Tên file CV | Số Lines | Số Sections | Sections giữ lại | Số Chunks | Trạng thái |",
        "|---:|---|---:|---:|---:|---:|---|",
    ]

    for idx, item in enumerate(results, start=1):
        if item.get("error"):
            md.append(f"| {idx} | `{item['filename']}` | - | - | - | - | Lỗi: {item['error']} |")
        else:
            md.append(
                f"| {idx} | `{item['filename']}` | {len(item['lines'])} | "
                f"{len(item['sections'])} | {item['kept_sections_count']} | {len(item['chunks'])} | OK |"
            )

    md.append("")

    for idx, item in enumerate(results, start=1):
        md.append("---")
        md.append("")
        md.append(f"## {idx}. {item['filename']}")
        md.append("")

        if item.get("error"):
            md.append(f"**Lỗi xử lý:** `{item['error']}`")
            md.append("")
            continue

        # 1. Raw text
        md.append("### 1. Toàn bộ nội dung nhận dạng (Raw Text)")
        md.append("")
        md.append(_fence_block(item["raw_text"]))
        md.append("")

        # 2. Lines
        lines = item["lines"]
        md.append(f"### 2. Tách thành Lines ({len(lines)} lines)")
        md.append("")
        line_rows = [
            f"[{i:03d} | p.{ln.page} | size={ln.size:.1f} | bold={ln.bold}] {ln.text}"
            for i, ln in enumerate(lines, start=1)
        ]
        md.append(_fence_block("\n".join(line_rows)))
        md.append("")

        # 3. Sections
        sections = item["sections"]
        md.append(f"### 3. Tách thành Sections ({len(sections)} sections)")
        md.append("")
        if not sections:
            md.append("_Không nhận diện được section nào._")
            md.append("")
        else:
            for s_idx, sec in enumerate(sections, start=1):
                status = "KEEP" if sec.name.strip().upper() in MATCHING_SECTIONS else "SKIP"
                sec_body = "\n".join(ln.text for ln in sec.lines)
                md.append(
                    f"#### Section {s_idx}: `{sec.name}` | Title: `{sec.title}` | Status: **{status}** ({len(sec.lines)} lines)"
                )
                md.append("")
                md.append(_fence_block(sec_body))
                md.append("")

        # 4. Chunks
        chunks = item["chunks"]
        md.append(f"### 4. Tách thành Chunks ({len(chunks)} chunks)")
        md.append("")
        if not chunks:
            md.append("_Không tạo được chunk nào._")
            md.append("")
        else:
            for ch in chunks:
                md.append(
                    f"#### Chunk {ch['index']} | Section: `{ch['section']}` | Header: `{ch['header']}`"
                )
                md.append("")
                md.append(_fence_block(ch["text"]))
                md.append("")

    return "\n".join(md)


def collect_pdf_files(input_path: Path) -> list[Path]:
    if not input_path.exists():
        raise FileNotFoundError(f"Không tìm thấy đường dẫn: {input_path}")
    if input_path.is_file():
        return [input_path]
    return sorted(input_path.glob("*.pdf"), key=lambda p: p.name.lower())


def main():
    parser = argparse.ArgumentParser(description="Inspect CV extraction pipeline and export Markdown report.")
    parser.add_argument(
        "--input",
        type=str,
        default=str(DEFAULT_INPUT_DIR),
        help="Đường dẫn tới file PDF hoặc thư mục chứa CV test (mặc định: data/CV_Test).",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=str(DEFAULT_OUTPUT_MD),
        help="Đường dẫn file báo cáo Markdown đầu ra (mặc định: docs/cv_extraction_report.md).",
    )
    args = parser.parse_args()

    pdf_files = collect_pdf_files(Path(args.input))
    if not pdf_files:
        print(f"Không tìm thấy file PDF nào trong: {args.input}")
        return

    chunker = _build_chunker()
    results: list[dict] = []

    print(f"Đang kiểm tra {len(pdf_files)} CV...")
    for pdf_path in pdf_files:
        try:
            data = inspect_single_cv(pdf_path, chunker)
            results.append(data)
            print(
                f"  [OK] {pdf_path.name}: {len(data['lines'])} lines | "
                f"{len(data['sections'])} sections | {len(data['chunks'])} chunks"
            )
        except Exception as exc:
            results.append({"filename": pdf_path.name, "error": f"{type(exc).__name__}: {exc}"})
            print(f"  [ERR] {pdf_path.name}: {exc}")

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_cv_markdown(results), encoding="utf-8")
    print(f"\nĐã xuất báo cáo Markdown: {output_path}")


if __name__ == "__main__":
    main()

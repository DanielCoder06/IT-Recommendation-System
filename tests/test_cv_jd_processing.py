import unittest
import numpy as np

from src.services.processing.cv_chunker import MATCHING_SECTIONS, structure_chunk
from src.services.processing.cv_structure import Line, split_sections
from src.services.processing.jd_classifier import JDCategory, classify_heading
from src.services.processing.jd_chunker import chunk_jd_text
from src.services.processing.jd_parser import split_jd_units
from src.services.processing.semantic_chunker import SemanticChunker


class _FakeModel:
    def encode(self, texts, normalize_embeddings=True, show_progress_bar=False):
        return np.ones((len(texts), 4), dtype=np.float32) * 0.5


class TestCVAndJDProcessing(unittest.TestCase):
    def test_cv_section_detection_and_filtering(self):
        lines = [
            Line(text="John Doe", size=16.0, bold=True, page=1),
            Line(text="SKILLS", size=13.0, bold=True, page=1),
            Line(text="Python, FastAPI, PostgreSQL", size=10.5, bold=False, page=1),
            Line(text="INTERESTS", size=13.0, bold=True, page=1),
            Line(text="Reading, Chess", size=10.5, bold=False, page=1),
            Line(text="EXPERIENCE", size=13.0, bold=True, page=1),
            Line(text="Backend Developer at Acme Corp", size=10.5, bold=False, page=1),
        ]
        sections = split_sections(lines)
        structured = structure_chunk(sections)
        kept = [c for c in structured if c.section in MATCHING_SECTIONS]

        kept_names = [c.section for c in kept]
        self.assertIn("SKILLS", kept_names)
        self.assertIn("EXPERIENCE", kept_names)
        self.assertNotIn("INTERESTS", kept_names)

    def test_semantic_chunker_empty_and_normal_text(self):
        chunker = SemanticChunker(embed_fn=lambda texts: np.ones((len(texts), 4), dtype=np.float32))
        self.assertEqual(chunker.chunk_text(""), [])
        self.assertEqual(chunker.chunk_text("   \n  "), [])

        chunks = chunker.chunk_text(
            "Built REST APIs with FastAPI and PostgreSQL. Deployed services using Docker.",
            header="EXPERIENCE",
        )
        self.assertGreaterEqual(len(chunks), 1)

    def test_jd_heading_classification_including_edge_headings(self):
        self.assertEqual(classify_heading("Requirements"), JDCategory.REQUIREMENT)
        self.assertEqual(classify_heading("Responsibilities"), JDCategory.RESPONSIBILITY)
        self.assertEqual(classify_heading("Benefits"), JDCategory.BENEFIT)
        self.assertEqual(classify_heading("About Us"), JDCategory.COMPANY)

        # Record current behavior for headings mentioned in audit
        for heading in [
            "What You'll Have",
            "What You Will Have",
            "What We're Looking For",
            "What You Need to Succeed",
        ]:
            cat = classify_heading(heading)
            self.assertIn(cat, (JDCategory.REQUIREMENT, JDCategory.RESPONSIBILITY, JDCategory.GENERAL))

    def test_jd_chunking_and_no_core_chunks(self):
        jd_text = (
            "About Us:\nWe are a tech company.\n\n"
            "Requirements:\n- 2+ years of Python.\n- Experience with FastAPI.\n\n"
            "Responsibilities:\n- Build backend APIs.\n"
        )
        units = split_jd_units(jd_text)
        self.assertGreater(len(units), 0)

        chunks = chunk_jd_text(jd_text, max_words=120, model=_FakeModel())
        cats = {c["category"] for c in chunks}
        self.assertIn("REQUIREMENT", cats)
        self.assertIn("RESPONSIBILITY", cats)

        general_only_jd = "About Us:\nWe build great products and offer great perks."
        gen_chunks = chunk_jd_text(general_only_jd, max_words=120, model=_FakeModel())
        core_chunks = [c for c in gen_chunks if c["category"] in ("REQUIREMENT", "RESPONSIBILITY")]
        self.assertEqual(core_chunks, [])


if __name__ == "__main__":
    unittest.main()

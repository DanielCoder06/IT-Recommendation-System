import re
import logging
import threading
import numpy as np

from enum import Enum

from src.services.embeddings.embedding_model import encode_texts

logger = logging.getLogger(__name__)


class JDCategory(Enum):
    REQUIREMENT = "REQUIREMENT"
    RESPONSIBILITY = "RESPONSIBILITY"
    BENEFIT = "BENEFIT"
    COMPANY = "COMPANY"
    ANTI_REQ = "ANTI_REQ"
    GENERAL = "GENERAL"


# ==================== EXACT KEYWORDS ====================

EXACT_KEYWORDS = {
    JDCategory.REQUIREMENT: [
        "about you", "your profile", "requirement", "requirements",
        "qualification", "qualifications", "what you bring",
        "what you'll bring", "what you will bring",
        "who you are", "what we are looking for",
        "we are looking for", "who we're looking for",
        "great fit", "a plus", "nice to have", "bonus", "essential",
        "desirable experience", "must-haves", "must have",
        "skills and experience", "desired skills", "your skills",
        "skills required", "what you need", "what you need to succeed",
        "minimum qualifications", "basic qualifications",
        "preferred qualifications", "candidate profile",
        "prerequisites", "tech stack", "competencies", "profile",
        "what you'll have", "what you will have","what you need to succeed",
        "what we're looking for","what we are looking for"
    ],

    JDCategory.RESPONSIBILITY: [
        "your job", "your role", "responsibility",
        "responsibilities", "key responsibilities",
        "what you will do", "what you'll do",
        "what you will be doing", "what you'll be doing",
        "your mission", "the technical challenge", "tasks",
        "position summary", "your tasks", "description",
        "duties", "the role", "about the role",
        "scope of work", "role overview", "what to expect",
        "day-to-day", "daily tasks", "how you'll contribute",
        "how you will contribute", "areas of responsibility"
    ],

    JDCategory.BENEFIT: [
        "benefit", "benefits", "perks", "what we offer", "why us",
        "your benefits", "what we can offer you", "total rewards",
        "why collaborate", "what's in it for you",
        "compensation", "remuneration", "our offer", "we offer",
        "why join us", "why work with us", "employee benefits",
        "what you get", "what you will get", "advantages"
    ],

    JDCategory.COMPANY: [
        "about our company", "about the company", "about us",
        "who we are", "the team", "about the opportunity",
        "our community", "company overview", "company profile",
        "our mission", "our story", "working at",
        "join our team", "meet the team"
    ],

    JDCategory.ANTI_REQ: [
        "not looking for", "don't apply if",
        "not for you if", "this role is not for you if",
        "who this is not for"
    ]
}


# ==================== SEMANTIC ANCHORS ====================

ANCHOR_TEXTS = {
    JDCategory.REQUIREMENT: (
        "Qualifications, core skills, technical requirements, "
        "experience required, candidate profile, prerequisites, "
        "who you are, what you bring"
    ),

    JDCategory.RESPONSIBILITY: (
        "Day to day responsibilities, key duties, daily tasks, "
        "accountability, in this role you will, scope of work, "
        "what you will do"
    ),

    JDCategory.BENEFIT: (
        "Compensation, perks, employee benefits, health insurance, "
        "flexible working, salary, why join us, what we offer"
    ),

    JDCategory.COMPANY: (
        "Company overview, about us, company culture, who we are, "
        "our team, mission statement, our story"
    ),

    JDCategory.ANTI_REQ: (
        "What we are not looking for, you are not a good fit, "
        "don't apply if, disqualifiers"
    )
}


# ==================== EMBEDDING CACHE ====================

_anchor_embeddings = None
_anchor_lock = threading.Lock()


def _get_anchor_embeddings():
    """
    Sinh embedding cho các category một lần duy nhất.
    Sử dụng encoder tập trung từ embedding_model.py.
    """

    global _anchor_embeddings

    if _anchor_embeddings is None:

        with _anchor_lock:

            if _anchor_embeddings is None:

                categories = list(ANCHOR_TEXTS.keys())

                vectors = encode_texts([
                    ANCHOR_TEXTS[category]
                    for category in categories
                ])

                _anchor_embeddings = {
                    category: vectors[index]
                    for index, category in enumerate(categories)
                }

                logger.info(
                    "Đã khởi tạo embedding cho %d JD categories.",
                    len(categories)
                )

    return _anchor_embeddings


# ==================== HEADING CLASSIFICATION ====================

def classify_heading(
    heading_text: str,
    threshold: float = 0.45
) -> JDCategory:
    """
    Phân loại heading JD.

    Ưu tiên:
    1. Exact keyword matching.
    2. Semantic similarity bằng SentenceTransformer.
    """

    if not heading_text or not heading_text.strip():
        return JDCategory.GENERAL

    text_lower = heading_text.lower()

    # 1. Keyword matching
    for category, keywords in EXACT_KEYWORDS.items():

        for keyword in keywords:

            pattern = r'\b' + re.escape(keyword) + r'\b'

            if re.search(pattern, text_lower):
                return category

    # 2. Semantic embedding fallback
    anchors = _get_anchor_embeddings()

    heading_emb = encode_texts([heading_text])[0]

    best_category = JDCategory.GENERAL
    max_similarity = 0.0

    for category, anchor_emb in anchors.items():

        similarity = float(
            np.dot(heading_emb, anchor_emb)
        )

        if similarity > max_similarity and similarity >= threshold:

            max_similarity = similarity
            best_category = category

    return best_category
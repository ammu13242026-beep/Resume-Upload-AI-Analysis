"""Unit tests for PDF/DOCX/TXT extraction, OCR detection, skill matching, and scoring."""

from pathlib import Path
import pytest

from config import DEFAULT_TECHNICAL_SKILLS
from services.info_extractor import extract_candidate_profile, extract_skills
from services.scoring_engine import score_resume
from services.text_extractor import OCRRequiredError, extract_text

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "sample_resumes"


def test_extract_pdf_docx_txt_and_scanned_pdf():
    pdf_res = extract_text(str(SAMPLES_DIR / "maya_lin_resume.pdf"), "pdf")
    assert "Maya Lin" in pdf_res.text
    assert "PostgreSQL" in pdf_res.text

    docx_res = extract_text(str(SAMPLES_DIR / "jordan_patel_resume.docx"), "docx")
    assert "Jordan Patel" in docx_res.text
    assert "Azure" in docx_res.text

    txt_res = extract_text(str(SAMPLES_DIR / "elena_gomez_resume.txt"), "txt")
    assert "Elena Gomez" in txt_res.text
    assert "React" in txt_res.text

    with pytest.raises(OCRRequiredError):
        extract_text(str(SAMPLES_DIR / "scanned_no_text_sample.pdf"), "pdf")


def test_candidate_profile_confidence_and_24_skills_deduplication():
    text = """
    Priya Nair
    priya.nair@techcorp.io | +1 (650) 555-8821

    SKILLS
    python, PYTHON, Java, JavaScript, C, C++, C#, PHP, HTML, CSS,
    React, Angular, Node.js, Flask, Django, SQL, MySQL, PostgreSQL,
    MongoDB, AWS, Azure, Docker, Kubernetes, Git, Machine Learning
    """
    profile = extract_candidate_profile(text, vocabulary=DEFAULT_TECHNICAL_SKILLS)
    assert profile["name"] == "Priya Nair"
    assert profile["email"] == "priya.nair@techcorp.io"
    assert profile["phone"] is not None
    assert profile["confidence"]["name"]["verified"] is False
    assert profile["confidence"]["email"]["level"] == "high"

    detected_names = [s["skill_name"] for s in profile["skills"]]
    assert len(detected_names) == 24
    assert len(set(detected_names)) == 24

    # Ensure JavaScript alone does NOT trigger Java, and C# doesn't trigger bare C
    js_only = extract_skills("Built frontend apps with JavaScript, React, and C#.", vocabulary=DEFAULT_TECHNICAL_SKILLS)
    js_names = {s["skill_name"] for s in js_only}
    assert "JavaScript" in js_names
    assert "C#" in js_names
    assert "Java" not in js_names
    assert "C" not in js_names


def test_scoring_engine_weights_and_explainability():
    txt = (SAMPLES_DIR / "elena_gomez_resume.txt").read_text(encoding="utf-8")
    skills = extract_skills(txt, vocabulary=DEFAULT_TECHNICAL_SKILLS)
    result = score_resume(txt, detected_skills=skills)

    expected_overall = round(
        result["impact_score"] * 0.35
        + result["brevity_score"] * 0.20
        + result["style_score"] * 0.25
        + result["soft_skills_score"] * 0.20,
        1,
    )
    assert result["overall_score"] == expected_overall
    assert 0 <= result["overall_score"] <= 100
    assert "heuristic" in result["explanation"]["method_notice"].lower()
    assert len(result["explanation"]["factors"]["impact"]) >= 1
    assert isinstance(result["explanation"]["suggestions"], list)

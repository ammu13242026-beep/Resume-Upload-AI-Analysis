"""Candidate profile parsing and configurable technical skill extraction."""

import re
from config import DEFAULT_TECHNICAL_SKILLS

EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")

# Supports international formats (+1-555-234-5678, +44 20 7946 0958, (555) 234-5678, 555.234.5678, etc.)
PHONE_REGEX = re.compile(
    r"(?:(?:\+?\d{1,3}[\s.\-]?)?(?:\(?\d{2,4}\)?[\s.\-]?)\d{3,4}[\s.\-]?\d{3,4}(?:[\s.\-]?\d{1,4})?)"
)

NON_NAME_KEYWORDS = {
    "resume",
    "curriculum",
    "vitae",
    "cv",
    "profile",
    "summary",
    "objective",
    "experience",
    "education",
    "skills",
    "contact",
    "phone",
    "email",
    "address",
    "linkedin",
    "github",
    "portfolio",
    "page",
    "confidential",
}

# Explicit safe patterns for tricky skill tokens (e.g., C, C++, C#, Node.js)
SPECIAL_SKILL_PATTERNS = {
    "c++": re.compile(r"(?<![A-Za-z0-9_])c\+\+(?![A-Za-z0-9_])", re.IGNORECASE),
    "c#": re.compile(r"(?<![A-Za-z0-9_])c#(?![A-Za-z0-9_])", re.IGNORECASE),
    "c": re.compile(r"(?<![A-Za-z0-9_+#])c(?![A-Za-z0-9_+#.])", re.IGNORECASE),
    "node.js": re.compile(r"(?<![A-Za-z0-9_])node(?:\.js|js)?(?![A-Za-z0-9_])", re.IGNORECASE),
    "sql": re.compile(r"(?<![A-Za-z0-9_])sql(?![A-Za-z0-9_])", re.IGNORECASE),
    "java": re.compile(r"(?<![A-Za-z0-9_])java(?![A-Za-z0-9_])", re.IGNORECASE),
}


def extract_email(text: str) -> tuple[str | None, dict]:
    if not text:
        return None, {"level": "not_found", "verified": False, "note": "No email address detected."}
    matches = EMAIL_REGEX.findall(text)
    if not matches:
        return None, {"level": "not_found", "verified": False, "note": "No email pattern matched."}
    email = matches[0].strip()
    level = "high" if len(matches) == 1 else "medium"
    note = (
        "Single clear email address matched via regex."
        if len(matches) == 1
        else f"Multiple emails found ({len(matches)}); selected first match—please verify."
    )
    return email, {"level": level, "verified": False, "note": note}


def extract_phone(text: str) -> tuple[str | None, dict]:
    if not text:
        return None, {"level": "not_found", "verified": False, "note": "No phone number detected."}

    candidates = []
    for m in PHONE_REGEX.finditer(text):
        raw = m.group(0).strip()
        digits = re.sub(r"\D", "", raw)
        # Filter out years like 2020-2024 or short numbers
        if 10 <= len(digits) <= 15:
            # Reject obvious date ranges like 2021-2024 or 01/02/2023
            if re.match(r"^(19|20)\d{2}[\s.\-]?(19|20)\d{2}$", digits):
                continue
            candidates.append(raw)

    if not candidates:
        return None, {"level": "not_found", "verified": False, "note": "No valid 10-15 digit phone number matched."}

    phone = candidates[0]
    level = "high" if len(candidates) == 1 else "medium"
    note = (
        "Phone format matched via heuristic pattern; verify formatting."
        if len(candidates) == 1
        else "Multiple phone-like numbers detected; selected primary header match."
    )
    return phone, {"level": level, "verified": False, "note": note}


def extract_name(text: str, email: str | None = None) -> tuple[str | None, dict]:
    """Heuristically infer candidate name from top resume lines with explicit confidence level."""
    if not text:
        return None, {"level": "not_found", "verified": False, "note": "No text available to infer name."}

    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]

    # 1. Check explicit label e.g. "Name: Jane Doe"
    for line in lines[:12]:
        m = re.match(r"^(?:candidate\s+)?name\s*[:\-]\s*(.+)$", line, re.IGNORECASE)
        if m:
            val = re.sub(r"[|•·].*$", "", m.group(1)).strip()
            if 2 <= len(val.split()) <= 4 and not EMAIL_REGEX.search(val):
                return val, {
                    "level": "high",
                    "verified": False,
                    "note": "Matched explicit 'Name:' label; human verification recommended.",
                }

    # 2. Inspect top header lines for a clean 2-4 word proper-name candidate
    for idx, line in enumerate(lines[:8]):
        # Split on pipe or bullet if contact info shares the first line
        segment = re.split(r"\s*[|•·]\s*", line)[0].strip()
        if not segment or EMAIL_REGEX.search(segment) or "http" in segment.lower() or "www." in segment.lower():
            continue
        if any(ch.isdigit() for ch in segment):
            continue
        cleaned = re.sub(r"[^A-Za-z'\-\s.]", "", segment).strip()
        words = [w for w in cleaned.split() if w]
        if not (2 <= len(words) <= 4):
            continue
        lowered = {w.lower().strip(".") for w in words}
        if lowered & NON_NAME_KEYWORDS:
            continue
        # Ensure words look like name tokens
        if all(re.match(r"^[A-Za-z][A-Za-z'\-.]*$", w) for w in words):
            level = "high" if idx <= 1 else "medium"
            return " ".join(words), {
                "level": level,
                "verified": False,
                "note": "Inferred heuristically from top resume header; verify accuracy.",
            }

    # 3. Low-confidence fallback from email local part (e.g. jane.doe@...)
    if email and "@" in email:
        local = email.split("@", 1)[0]
        parts = [p for p in re.split(r"[._\-]+", local) if p.isalpha() and len(p) > 1]
        if 2 <= len(parts) <= 3:
            guess = " ".join(p.capitalize() for p in parts)
            return guess, {
                "level": "low",
                "verified": False,
                "note": "Low-confidence fallback inferred from email address; verification required.",
            }

    return None, {
        "level": "not_found",
        "verified": False,
        "note": "Could not reliably infer candidate name from resume header.",
    }


def _compile_skill_pattern(skill_name: str) -> re.Pattern:
    key = skill_name.strip().lower()
    if key in SPECIAL_SKILL_PATTERNS:
        return SPECIAL_SKILL_PATTERNS[key]
    escaped = re.escape(skill_name.strip())
    # Allow flexible whitespace for multi-word skills like "Machine Learning"
    escaped = escaped.replace(r"\ ", r"\s+")
    return re.compile(rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])", re.IGNORECASE)


def extract_skills(text: str, vocabulary: list[dict] | None = None) -> list[dict]:
    """Detect unique skills from the configurable vocabulary (case-insensitive, deduplicated)."""
    if not text:
        return []

    vocab = vocabulary if vocabulary is not None else DEFAULT_TECHNICAL_SKILLS
    detected = []
    seen_names = set()

    for entry in vocab:
        name = entry["skill_name"].strip()
        lowered = name.lower()
        if lowered in seen_names:
            continue
        pattern = _compile_skill_pattern(name)
        if pattern.search(text):
            seen_names.add(lowered)
            detected.append({
                "skill_name": name,
                "skill_category": entry["skill_category"],
            })

    return detected


def extract_candidate_profile(text: str, vocabulary: list[dict] | None = None) -> dict:
    """Extract candidate personal details (with confidence) and technical skills."""
    email, email_conf = extract_email(text)
    phone, phone_conf = extract_phone(text)
    name, name_conf = extract_name(text, email=email)
    skills = extract_skills(text, vocabulary=vocabulary)

    return {
        "name": name,
        "email": email,
        "phone": phone,
        "confidence": {
            "name": name_conf,
            "email": email_conf,
            "phone": phone_conf,
        },
        "skills": skills,
    }

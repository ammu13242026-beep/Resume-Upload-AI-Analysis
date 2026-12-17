"""Transparent, configurable heuristic resume scoring engine."""

import re
from config import DEFAULT_SCORING_WEIGHTS

ACTION_VERBS = {
    "accelerated", "achieved", "architected", "automated", "built", "collaborated",
    "coordinated", "created", "decreased", "delivered", "deployed", "designed",
    "developed", "devised", "drove", "engineered", "enhanced", "established",
    "executed", "expanded", "facilitated", "generated", "guided", "implemented",
    "improved", "increased", "initiated", "integrated", "launched", "led",
    "managed", "mentored", "migrated", "modernized", "optimized", "orchestrated",
    "organized", "owned", "pioneered", "produced", "reduced", "refactored",
    "resolved", "scaled", "shipped", "simplified", "spearheaded", "standardized",
    "streamlined", "supervised", "tested", "transformed", "upgraded", "validated",
}

SOFT_SKILL_TERMS = {
    "communication": [
        "communicated", "presentation", "presented", "stakeholder", "documentation",
        "technical writing", "reported", "briefed", "articulated", "written", "verbal",
    ],
    "teamwork": [
        "collaborated", "cross-functional", "team", "teamwork", "paired", "agile",
        "scrum", "peer review", "cooperated", "partnered", "collaborative",
    ],
    "leadership": [
        "led", "mentored", "coached", "supervised", "managed", "spearheaded",
        "directed", "guided", "ownership", "team lead", "trained", "onboarded",
    ],
    "problem_solving": [
        "solved", "troubleshot", "diagnosed", "debugged", "root cause", "analytical",
        "problem-solving", "investigated", "resolved", "optimized", "mitigated",
    ],
    "adaptability": [
        "adapted", "fast-paced", "self-starter", "learned", "transitioned",
        "flexible", "versatile", "pivoted", "continuous improvement", "resilient",
    ],
}

RECOMMENDED_SECTIONS = {
    "Summary / Objective": ["summary", "profile", "objective", "about me", "professional summary"],
    "Experience": ["experience", "work history", "employment", "career history", "professional experience"],
    "Education": ["education", "academic", "university", "degree", "bachelor", "master"],
    "Skills": ["skills", "technical skills", "competencies", "technologies", "tech stack"],
    "Projects": ["projects", "key projects", "personal projects", "portfolio"],
}

QUANTIFIED_METRIC_REGEX = re.compile(
    r"(?:\b\d+(?:\.\d+)?%|\$\s?\d[\d,]*(?:\.\d+)?[kKmMbB]?|\b\d+\+?\s*(?:users|clients|customers|requests|ms|seconds|minutes|hours|days|months|years|projects|engineers|members|tickets|endpoints|microservices|x)\b)",
    re.IGNORECASE,
)

FILLER_PHRASES = [
    "responsible for", "duties included", "worked on", "helped with",
    "hardworking", "team player", "go-getter", "synergy", "think outside the box",
    "references available upon request",
]


def normalize_weights(weights: dict | None = None) -> dict:
    """Validate and normalize scoring weights so they always sum to 1.0."""
    raw = dict(DEFAULT_SCORING_WEIGHTS)
    if weights:
        for k in raw:
            if k in weights and isinstance(weights[k], (int, float)) and weights[k] >= 0:
                raw[k] = float(weights[k])
    total = sum(raw.values())
    if total <= 0:
        return dict(DEFAULT_SCORING_WEIGHTS)
    return {k: round(v / total, 4) for k, v in raw.items()}


def _score_impact(text: str) -> tuple[float, list[str], list[str]]:
    lowered = text.lower()
    words = re.findall(r"[a-zA-Z]+", lowered)
    found_verbs = sorted({w for w in words if w in ACTION_VERBS})
    metrics = QUANTIFIED_METRIC_REGEX.findall(text)
    has_projects = bool(re.search(r"\b(projects?|built|developed|architected|deployed)\b", lowered))

    # Action verb score (up to 40 pts for >= 10 distinct action verbs)
    verb_pts = min(40.0, (len(found_verbs) / 10.0) * 40.0)
    # Quantifiable metrics score (up to 40 pts for >= 5 metrics)
    metric_pts = min(40.0, (len(metrics) / 5.0) * 40.0)
    # Project & accomplishment context (up to 20 pts)
    accomplishment_hits = len(
        re.findall(r"\b(achieved|delivered|improved|reduced|increased|launched|scaled|saved)\b", lowered)
    )
    proj_pts = (10.0 if has_projects else 0.0) + min(10.0, accomplishment_hits * 2.5)

    score = round(min(100.0, verb_pts + metric_pts + proj_pts), 1)
    factors = [
        f"Action verbs detected: {len(found_verbs)} unique ({', '.join(found_verbs[:6]) or 'none'})",
        f"Quantifiable metrics/outcomes found: {len(metrics)}",
        f"Accomplishment & project indicators: {'present' if has_projects else 'limited'}",
    ]
    suggestions = []
    if len(found_verbs) < 6:
        suggestions.append("Start bullet points with strong action verbs (e.g., Engineered, Automated, Reduced, Led).")
    if len(metrics) < 3:
        suggestions.append("Add quantifiable results (percentages, latency reductions, revenue, or user scale) to your bullets.")
    return score, factors, suggestions


def _score_brevity(text: str) -> tuple[float, list[str], list[str]]:
    words = re.findall(r"\b\w+\b", text)
    word_count = len(words)
    sentences = [s.strip() for s in re.split(r"[.!?\n]+", text) if len(s.strip().split()) >= 3]
    avg_sentence_len = (sum(len(s.split()) for s in sentences) / len(sentences)) if sentences else 0.0

    # Length optimality: peak 280-850 words
    if 280 <= word_count <= 850:
        len_pts = 45.0
    elif 150 <= word_count < 280:
        len_pts = 28.0 + ((word_count - 150) / 130.0) * 17.0
    elif 850 < word_count <= 1300:
        len_pts = 45.0 - ((word_count - 850) / 450.0) * 18.0
    elif word_count < 150:
        len_pts = max(8.0, (word_count / 150.0) * 28.0)
    else:
        len_pts = 18.0

    # Repetition check (lexical diversity of content words >= 4 chars)
    content_words = [w.lower() for w in words if len(w) >= 4]
    diversity = (len(set(content_words)) / len(content_words)) if content_words else 0.0
    diversity_pts = min(30.0, (diversity / 0.55) * 30.0)

    # Conciseness & filler check
    lowered = text.lower()
    filler_hits = sum(1 for p in FILLER_PHRASES if p in lowered)
    if 6 <= avg_sentence_len <= 18:
        clarity_pts = 25.0
    elif avg_sentence_len < 6:
        clarity_pts = 16.0
    else:
        clarity_pts = max(8.0, 25.0 - (avg_sentence_len - 18) * 1.1)
    clarity_pts = max(0.0, clarity_pts - filler_hits * 4.0)

    score = round(min(100.0, len_pts + diversity_pts + clarity_pts), 1)
    factors = [
        f"Word count: {word_count} words (optimal range: 280–850)",
        f"Vocabulary diversity ratio: {diversity:.2f}",
        f"Average line/sentence length: {avg_sentence_len:.1f} words; cliché phrases: {filler_hits}",
    ]
    suggestions = []
    if word_count < 250:
        suggestions.append("Expand project and experience descriptions with concrete technical details (aim for 350–750 words).")
    elif word_count > 950:
        suggestions.append("Trim older or repetitive details to keep the resume concise and scannable.")
    if filler_hits > 0:
        suggestions.append("Replace passive phrases like 'responsible for' or 'worked on' with direct impact statements.")
    return score, factors, suggestions


def _score_style(text: str) -> tuple[float, list[str], list[str], list[str]]:
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    lowered = text.lower()

    # Section organization
    present_sections = []
    missing_sections = []
    for section_label, keywords in RECOMMENDED_SECTIONS.items():
        if any(re.search(rf"\b{re.escape(kw)}\b", lowered) for kw in keywords):
            present_sections.append(section_label)
        else:
            missing_sections.append(section_label)

    section_pts = (len(present_sections) / len(RECOMMENDED_SECTIONS)) * 45.0

    # Bullet usage & structured formatting
    bullet_lines = sum(1 for ln in lines if re.match(r"^([•\-*▪‣]|\d+\.)\s+", ln))
    bullet_pts = min(25.0, (bullet_lines / 8.0) * 25.0)

    # Presentation & readability signals (contact info, balanced line lengths, no excessive ALL CAPS body)
    all_caps_long = sum(1 for ln in lines if len(ln) > 35 and ln.isupper())
    has_email = bool(re.search(r"@", text))
    has_links_or_contact = has_email or bool(re.search(r"\b(linkedin|github|portfolio)\b", lowered))
    readability_pts = 30.0 - min(15.0, all_caps_long * 5.0) - (0.0 if has_links_or_contact else 8.0)

    score = round(min(100.0, max(0.0, section_pts + bullet_pts + readability_pts)), 1)
    factors = [
        f"Recommended sections present: {len(present_sections)}/{len(RECOMMENDED_SECTIONS)} ({', '.join(present_sections) or 'none'})",
        f"Structured bullet points detected: {bullet_lines}",
        f"Formatting consistency penalties (long ALL-CAPS lines): {all_caps_long}",
    ]
    suggestions = []
    if missing_sections:
        suggestions.append(f"Consider adding clearly labeled section(s): {', '.join(missing_sections)}.")
    if bullet_lines < 5:
        suggestions.append("Use concise bullet points under experience and projects to improve recruiter scannability.")
    return score, factors, suggestions, missing_sections


def _score_soft_skills(text: str) -> tuple[float, list[str], list[str]]:
    lowered = text.lower()
    matched_categories = {}
    for category, terms in SOFT_SKILL_TERMS.items():
        hits = [t for t in terms if re.search(rf"\b{re.escape(t)}\b", lowered)]
        if hits:
            matched_categories[category] = hits

    # Up to 20 points per soft-skill pillar (5 pillars = 100 pts)
    raw_score = 0.0
    for cat, hits in matched_categories.items():
        raw_score += min(20.0, 12.0 + (len(hits) - 1) * 4.0)

    score = round(min(100.0, raw_score), 1)
    pretty_cats = [k.replace("_", " ").title() for k in matched_categories]
    factors = [
        f"Soft-skill dimensions evidenced: {len(matched_categories)}/5 ({', '.join(pretty_cats) or 'none'})",
    ]
    for cat, hits in matched_categories.items():
        factors.append(f"{cat.replace('_', ' ').title()}: matched {', '.join(hits[:4])}")

    suggestions = []
    missing_pillars = [
        k.replace("_", " ") for k in SOFT_SKILL_TERMS if k not in matched_categories
    ]
    if missing_pillars:
        suggestions.append(
            f"Highlight real examples demonstrating {', '.join(missing_pillars[:3])} in project or team contexts."
        )
    return score, factors, suggestions


def score_resume(text: str, detected_skills: list[dict] | None = None, weights: dict | None = None) -> dict:
    """Calculate transparent weighted heuristic scores and actionable feedback."""
    w = normalize_weights(weights)
    if not text or not text.strip():
        return {
            "impact_score": 0.0,
            "brevity_score": 0.0,
            "style_score": 0.0,
            "soft_skills_score": 0.0,
            "overall_score": 0.0,
            "weights": w,
            "explanation": {
                "method_notice": "Heuristic rule-based NLP evaluation (not black-box ML or an automated hiring decision).",
                "factors": {},
                "strengths": [],
                "areas_for_improvement": ["No readable resume text was available for scoring."],
                "missing_sections": list(RECOMMENDED_SECTIONS.keys()),
                "suggestions": ["Upload a readable PDF, DOCX, or TXT resume."],
                "quality_summary": "Scoring could not run because no text was extracted.",
            },
        }

    impact, impact_factors, impact_sugg = _score_impact(text)
    brevity, brevity_factors, brevity_sugg = _score_brevity(text)
    style, style_factors, style_sugg, missing_sections = _score_style(text)
    soft_skills, soft_factors, soft_sugg = _score_soft_skills(text)

    overall = round(
        (impact * w["impact"])
        + (brevity * w["brevity"])
        + (style * w["style"])
        + (soft_skills * w["soft_skills"]),
        1,
    )

    strengths = []
    areas_for_improvement = []
    component_pairs = [
        ("Impact & Quantifiable Results", impact),
        ("Brevity & Conciseness", brevity),
        ("Structure & Style", style),
        ("Soft Skills & Collaboration", soft_skills),
    ]
    for label, val in component_pairs:
        if val >= 72:
            strengths.append(f"Strong {label} ({val}/100).")
        elif val < 55:
            areas_for_improvement.append(f"{label} scored {val}/100 and can be strengthened.")

    skill_count = len(detected_skills or [])
    if skill_count >= 6:
        strengths.append(f"Broad verified vocabulary coverage ({skill_count} technical skills identified).")
    elif skill_count <= 2:
        areas_for_improvement.append("Few recognized technical skills matched; include a dedicated Technical Skills section.")

    if not strengths:
        strengths.append("Baseline resume structure detected; targeted refinements can lift overall score.")

    suggestions = impact_sugg + brevity_sugg + style_sugg + soft_sugg
    if skill_count < 4:
        suggestions.append("Explicitly list core languages, frameworks, databases, and cloud tools you have used.")

    if overall >= 80:
        tier = "Strong & Well-Structured"
    elif overall >= 60:
        tier = "Solid Foundation with Room to Sharpen"
    else:
        tier = "Needs Structural & Impact Improvements"

    quality_summary = (
        f"Overall heuristic score is {overall}/100 ({tier}). "
        f"Impact ({impact}), Brevity ({brevity}), Style ({style}), and Soft Skills ({soft_skills}) "
        f"were evaluated using transparent, weighted rule-based indicators without demographic profiling."
    )

    return {
        "impact_score": impact,
        "brevity_score": brevity,
        "style_score": style,
        "soft_skills_score": soft_skills,
        "overall_score": overall,
        "weights": w,
        "explanation": {
            "method_notice": (
                "Scores are computed via deterministic regex-based NLP and a configurable weighted heuristic model "
                "(Impact 35%, Brevity 20%, Style 25%, Soft Skills 20% by default). They are advisory quality indicators "
                "and never evaluate protected attributes or make automated hiring decisions."
            ),
            "factors": {
                "impact": impact_factors,
                "brevity": brevity_factors,
                "style": style_factors,
                "soft_skills": soft_factors,
            },
            "strengths": strengths,
            "areas_for_improvement": areas_for_improvement,
            "missing_sections": missing_sections,
            "suggestions": suggestions,
            "quality_summary": quality_summary,
        },
    }

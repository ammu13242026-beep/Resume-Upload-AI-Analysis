"""CSV report exporter with spreadsheet formula-injection neutralization."""

import csv
import io

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value) -> str:
    """Prevent spreadsheet formula injection (CSV/DDE attacks) on exported cells."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in FORMULA_PREFIXES:
        return "'" + text
    return text


def export_candidates_csv(resumes: list, mode: str = "candidates") -> str:
    """
    Generate CSV string for HR Admin reports.
    mode:
      - 'candidates': full candidate details + skills + all 5 scores + date + status
      - 'skills': candidate skill list breakdown
      - 'scores': focused scoring breakdown report
    """
    output = io.StringIO()
    writer = csv.writer(output)

    if mode == "skills":
        writer.writerow([
            "Candidate Name",
            "Email",
            "Phone",
            "Skill Name",
            "Skill Category",
            "Overall Score",
            "Upload Date",
            "Processing Status",
        ])
        for resume in resumes:
            cand = resume.candidate
            score = resume.score
            upload_str = resume.uploaded_at.strftime("%Y-%m-%d %H:%M") if resume.uploaded_at else ""
            if cand and cand.skills:
                for sk in cand.skills:
                    writer.writerow([
                        sanitize_csv_cell(cand.name or "Not Detected"),
                        sanitize_csv_cell(cand.email or ""),
                        sanitize_csv_cell(cand.phone or ""),
                        sanitize_csv_cell(sk.skill_name),
                        sanitize_csv_cell(sk.skill_category),
                        sanitize_csv_cell(f"{score.overall_score:.1f}" if score else ""),
                        sanitize_csv_cell(upload_str),
                        sanitize_csv_cell(resume.processing_status),
                    ])
            else:
                writer.writerow([
                    sanitize_csv_cell(cand.name if cand else "Not Detected"),
                    sanitize_csv_cell(cand.email if cand else ""),
                    sanitize_csv_cell(cand.phone if cand else ""),
                    sanitize_csv_cell("None"),
                    sanitize_csv_cell(""),
                    sanitize_csv_cell(f"{score.overall_score:.1f}" if score else ""),
                    sanitize_csv_cell(upload_str),
                    sanitize_csv_cell(resume.processing_status),
                ])
        return output.getvalue()

    if mode == "scores":
        writer.writerow([
            "Candidate Name",
            "Email",
            "Resume Filename",
            "Impact Score",
            "Brevity Score",
            "Style Score",
            "Soft Skills Score",
            "Overall Score",
            "Upload Date",
            "Processing Status",
        ])
        for resume in resumes:
            cand = resume.candidate
            score = resume.score
            upload_str = resume.uploaded_at.strftime("%Y-%m-%d %H:%M") if resume.uploaded_at else ""
            writer.writerow([
                sanitize_csv_cell(cand.name if cand and cand.name else "Not Detected"),
                sanitize_csv_cell(cand.email if cand and cand.email else ""),
                sanitize_csv_cell(resume.filename),
                sanitize_csv_cell(f"{score.impact_score:.1f}" if score else ""),
                sanitize_csv_cell(f"{score.brevity_score:.1f}" if score else ""),
                sanitize_csv_cell(f"{score.style_score:.1f}" if score else ""),
                sanitize_csv_cell(f"{score.soft_skills_score:.1f}" if score else ""),
                sanitize_csv_cell(f"{score.overall_score:.1f}" if score else ""),
                sanitize_csv_cell(upload_str),
                sanitize_csv_cell(resume.processing_status),
            ])
        return output.getvalue()

    # Default 'candidates' mode with all required columns
    writer.writerow([
        "Candidate Name",
        "Email",
        "Phone",
        "Skills",
        "Impact Score",
        "Brevity Score",
        "Style Score",
        "Soft Skills Score",
        "Overall Score",
        "Upload Date",
        "Processing Status",
    ])
    for resume in resumes:
        cand = resume.candidate
        score = resume.score
        skills_str = ", ".join(s.skill_name for s in cand.skills) if cand and cand.skills else ""
        upload_str = resume.uploaded_at.strftime("%Y-%m-%d %H:%M") if resume.uploaded_at else ""
        writer.writerow([
            sanitize_csv_cell(cand.name if cand and cand.name else "Not Detected"),
            sanitize_csv_cell(cand.email if cand and cand.email else ""),
            sanitize_csv_cell(cand.phone if cand and cand.phone else ""),
            sanitize_csv_cell(skills_str),
            sanitize_csv_cell(f"{score.impact_score:.1f}" if score else ""),
            sanitize_csv_cell(f"{score.brevity_score:.1f}" if score else ""),
            sanitize_csv_cell(f"{score.style_score:.1f}" if score else ""),
            sanitize_csv_cell(f"{score.soft_skills_score:.1f}" if score else ""),
            sanitize_csv_cell(f"{score.overall_score:.1f}" if score else ""),
            sanitize_csv_cell(upload_str),
            sanitize_csv_cell(resume.processing_status),
        ])
    return output.getvalue()

"""Downloadable candidate analysis report generator."""

from datetime import datetime, timezone
import html


def generate_analysis_report_html(resume) -> str:
    """Build a self-contained, clean HTML analysis report for download."""
    candidate = resume.candidate
    score = resume.score
    explanation = score.explanation if score else {}
    grouped_skills = candidate.skills_by_category() if candidate else {}
    confidence = candidate.confidence if candidate else {}

    def esc(val):
        return html.escape(str(val or "Not Detected"))

    skills_html = ""
    if grouped_skills:
        for cat, items in grouped_skills.items():
            badges = " ".join(f'<span class="badge">{esc(s)}</span>' for s in items)
            skills_html += f"<div class='cat'><strong>{esc(cat)}:</strong> {badges}</div>"
    else:
        skills_html = "<p>No matching technical skills detected from the configured vocabulary.</p>"

    strengths_html = "".join(
        f"<li>{esc(item)}</li>" for item in explanation.get("strengths", [])
    ) or "<li>No major strengths recorded.</li>"

    improvements_html = "".join(
        f"<li>{esc(item)}</li>" for item in explanation.get("areas_for_improvement", [])
    ) or "<li>No critical improvements flagged.</li>"

    suggestions_html = "".join(
        f"<li>{esc(item)}</li>" for item in explanation.get("suggestions", [])
    ) or "<li>Maintain clarity and keep metrics up to date.</li>"

    missing_html = ", ".join(explanation.get("missing_sections", [])) or "None"

    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>TalentAI Resume Analysis Report - {esc(candidate.name if candidate else resume.filename)}</title>
<style>
  body {{ font-family: 'Segoe UI', Inter, Arial, sans-serif; color: #111827; background: #F8FAFC; margin: 0; padding: 32px; }}
  .container {{ max-width: 860px; margin: 0 auto; background: #fff; border-radius: 14px; padding: 36px; box-shadow: 0 10px 30px rgba(17,24,39,0.08); }}
  .header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #E5E7EB; padding-bottom: 18px; margin-bottom: 24px; }}
  .brand {{ font-size: 22px; font-weight: 800; color: #111827; }}
  .brand span {{ color: #7357FF; }}
  .meta {{ font-size: 12px; color: #6B7280; text-align: right; }}
  h2 {{ font-size: 16px; color: #111827; border-left: 4px solid #7357FF; padding-left: 10px; margin-top: 24px; }}
  .grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; margin-top: 12px; }}
  .card {{ background: #F8FAFC; border: 1px solid #E5E7EB; border-radius: 10px; padding: 14px; }}
  .score-box {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; margin-top: 12px; }}
  .score-item {{ text-align: center; background: #F8FAFC; border: 1px solid #E5E7EB; border-radius: 10px; padding: 12px 8px; }}
  .score-val {{ font-size: 24px; font-weight: 800; color: #7357FF; }}
  .score-lbl {{ font-size: 12px; color: #4B5563; margin-top: 4px; }}
  .badge {{ display: inline-block; background: #EDE9FE; color: #5B21B6; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; margin: 3px; }}
  .cat {{ margin-bottom: 8px; }}
  .disclaimer {{ margin-top: 28px; padding: 14px; background: #EFF6FF; border-left: 4px solid #20C5E8; font-size: 12px; color: #1E3A8A; border-radius: 6px; }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <div class="brand">Talent<span>AI</span> &middot; Resume Analysis Report</div>
    <div class="meta">Generated: {esc(generated_at)}<br>File: {esc(resume.filename)}</div>
  </div>

  <h2>Candidate Profile (Extracted Heuristically)</h2>
  <div class="grid">
    <div class="card"><strong>Name:</strong> {esc(candidate.name if candidate else None)}<br><small>Confidence: {esc((confidence.get('name') or {}).get('level', 'unknown'))}</small></div>
    <div class="card"><strong>Email:</strong> {esc(candidate.email if candidate else None)}<br><small>Confidence: {esc((confidence.get('email') or {}).get('level', 'unknown'))}</small></div>
    <div class="card"><strong>Phone:</strong> {esc(candidate.phone if candidate else None)}<br><small>Confidence: {esc((confidence.get('phone') or {}).get('level', 'unknown'))}</small></div>
    <div class="card"><strong>Status:</strong> {esc(resume.processing_status)}</div>
  </div>

  <h2>Explainable Resume Quality Scores (0-100)</h2>
  <div class="score-box">
    <div class="score-item"><div class="score-val">{score.overall_score if score else 0:.1f}</div><div class="score-lbl">Overall</div></div>
    <div class="score-item"><div class="score-val">{score.impact_score if score else 0:.1f}</div><div class="score-lbl">Impact (35%)</div></div>
    <div class="score-item"><div class="score-val">{score.brevity_score if score else 0:.1f}</div><div class="score-lbl">Brevity (20%)</div></div>
    <div class="score-item"><div class="score-val">{score.style_score if score else 0:.1f}</div><div class="score-lbl">Style (25%)</div></div>
    <div class="score-item"><div class="score-val">{score.soft_skills_score if score else 0:.1f}</div><div class="score-lbl">Soft Skills (20%)</div></div>
  </div>

  <h2>Detected Technical Skills</h2>
  <div class="card">{skills_html}</div>

  <h2>Quality Summary &amp; Recommendations</h2>
  <p>{esc(explanation.get("quality_summary", "No summary available."))}</p>
  <p><strong>Missing Recommended Sections:</strong> {esc(missing_html)}</p>
  <div class="grid">
    <div class="card"><strong>Strengths</strong><ul>{strengths_html}</ul></div>
    <div class="card"><strong>Areas for Improvement</strong><ul>{improvements_html}</ul></div>
  </div>
  <div class="card" style="margin-top: 12px;"><strong>Actionable Suggestions</strong><ul>{suggestions_html}</ul></div>

  <div class="disclaimer">
    <strong>Transparency &amp; Responsible Use Notice:</strong> TalentAI uses deterministic regex-based NLP and a transparent weighted heuristic scoring model. Scores reflect structural and content signals only, do not evaluate protected demographic attributes, and must never be used as an automated hiring or rejection decision.
  </div>
</div>
</body>
</html>"""

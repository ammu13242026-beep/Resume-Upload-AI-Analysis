"""Enterprise HR Admin Dashboard, Candidate Management, Analytics, and CSV Export routes."""

from collections import Counter
from datetime import datetime, timezone
import json
import os

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy.orm import joinedload

from config import SKILL_CATEGORIES
from extensions import db
from models import Candidate, ProcessingEvent, Resume, ResumeScore, Skill, SystemSetting, User
from services.csv_exporter import export_candidates_csv
from services.event_pipeline import get_scoring_weights, retry_resume_processing
from utils.security import admin_required

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _parse_date(val: str | None):
    if not val:
        return None
    try:
        return datetime.strptime(val.strip(), "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _filter_admin_resumes(args) -> tuple[list[Resume], dict]:
    """Shared candidate/resume filtering & sorting for Candidate Management and CSV Exports."""
    name_q = (args.get("name") or "").strip().lower()
    email_q = (args.get("email") or "").strip().lower()
    search_q = (args.get("q") or "").strip().lower()
    skill_q = (args.get("skill") or "").strip()
    status_q = (args.get("status") or "").strip().lower()
    min_score_raw = (args.get("min_score") or "").strip()
    max_score_raw = (args.get("max_score") or "").strip()
    date_from_raw = (args.get("date_from") or "").strip()
    date_to_raw = (args.get("date_to") or "").strip()
    sort_by = (args.get("sort") or "date_desc").strip()

    try:
        min_score = float(min_score_raw) if min_score_raw != "" else None
    except ValueError:
        min_score = None
    try:
        max_score = float(max_score_raw) if max_score_raw != "" else None
    except ValueError:
        max_score = None

    date_from = _parse_date(date_from_raw)
    date_to = _parse_date(date_to_raw)

    resumes = (
        Resume.query.options(
            joinedload(Resume.candidate),
            joinedload(Resume.score),
            joinedload(Resume.owner),
        )
        .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
        .all()
    )

    filtered = []
    for res in resumes:
        cand = res.candidate
        score = res.score

        if status_q and res.processing_status != status_q:
            continue

        if search_q:
            hay = " ".join([
                res.filename or "",
                cand.name if cand and cand.name else "",
                cand.email if cand and cand.email else "",
            ]).lower()
            if search_q not in hay:
                continue

        if name_q:
            if not cand or not cand.name or name_q not in cand.name.lower():
                continue

        if email_q:
            if not cand or not cand.email or email_q not in cand.email.lower():
                continue

        if skill_q:
            cand_skills = {s.skill_name.lower() for s in cand.skills} if cand else set()
            if skill_q.lower() not in cand_skills:
                continue

        if min_score is not None:
            if not score or score.overall_score < min_score:
                continue

        if max_score is not None:
            if not score or score.overall_score > max_score:
                continue

        if date_from and res.uploaded_at:
            dt = res.uploaded_at if res.uploaded_at.tzinfo else res.uploaded_at.replace(tzinfo=timezone.utc)
            if dt < date_from:
                continue

        if date_to and res.uploaded_at:
            dt = res.uploaded_at if res.uploaded_at.tzinfo else res.uploaded_at.replace(tzinfo=timezone.utc)
            if dt > date_to.replace(hour=23, minute=59, second=59):
                continue

        filtered.append(res)

    if sort_by == "date_asc":
        filtered.sort(key=lambda r: (r.uploaded_at or datetime.min.replace(tzinfo=timezone.utc), r.id))
    elif sort_by == "score_desc":
        filtered.sort(key=lambda r: (r.score.overall_score if r.score else -1.0), reverse=True)
    elif sort_by == "score_asc":
        filtered.sort(key=lambda r: (r.score.overall_score if r.score else 999.0))
    elif sort_by == "name_asc":
        filtered.sort(key=lambda r: ((r.candidate.name or "zzz").lower() if r.candidate else "zzz"))
    else:
        filtered.sort(key=lambda r: (r.uploaded_at or datetime.min.replace(tzinfo=timezone.utc), r.id), reverse=True)

    filters = {
        "q": search_q,
        "name": name_q,
        "email": email_q,
        "skill": skill_q,
        "status": status_q,
        "min_score": min_score_raw,
        "max_score": max_score_raw,
        "date_from": date_from_raw,
        "date_to": date_to_raw,
        "sort": sort_by,
    }
    return filtered, filters


@admin_bp.route("/")
@admin_bp.route("/dashboard")
@login_required
@admin_required
def overview():
    all_resumes = Resume.query.options(
        joinedload(Resume.candidate),
        joinedload(Resume.score),
    ).order_by(Resume.uploaded_at.desc()).all()

    total_resumes = len(all_resumes)
    sample_count = sum(1 for r in all_resumes if r.is_sample)
    user_uploaded_count = total_resumes - sample_count
    total_candidates = Candidate.query.count()
    completed = [r for r in all_resumes if r.processing_status == "completed"]
    failures = sum(1 for r in all_resumes if r.processing_status in ("failed", "ocr_required"))
    in_flight = sum(1 for r in all_resumes if r.processing_status in ("queued", "processing"))

    scores = [r.score.overall_score for r in completed if r.score]
    avg_score = round(sum(scores) / len(scores), 1) if scores else 0.0

    # Skill distribution & Top skills
    skill_counter = Counter()
    category_counter = Counter()
    for r in completed:
        if r.candidate:
            for sk in r.candidate.skills:
                skill_counter[sk.skill_name] += 1
                category_counter[sk.skill_category] += 1

    top_skills = skill_counter.most_common(10)

    # Score distribution buckets
    buckets = {"0–39": 0, "40–59": 0, "60–79": 0, "80–100": 0}
    for s in scores:
        if s < 40:
            buckets["0–39"] += 1
        elif s < 60:
            buckets["40–59"] += 1
        elif s < 80:
            buckets["60–79"] += 1
        else:
            buckets["80–100"] += 1

    # Processing status breakdown
    status_counts = Counter(r.processing_status for r in all_resumes)

    # Monthly / daily upload trends (sort chronologically by ISO key before formatting label)
    monthly_counts = Counter()
    daily_counts = Counter()
    for r in all_resumes:
        if r.uploaded_at:
            monthly_counts[r.uploaded_at.strftime("%Y-%m")] += 1
            daily_counts[r.uploaded_at.strftime("%Y-%m-%d")] += 1
    monthly_sorted = sorted(monthly_counts.items())[-6:]
    daily_sorted = [(k[5:], v) for k, v in sorted(daily_counts.items())[-10:]]

    recent_events = ProcessingEvent.query.order_by(ProcessingEvent.id.desc()).limit(8).all()

    charts = {
        "upload_trends": {
            "labels": [k for k, _ in daily_sorted],
            "values": [v for _, v in daily_sorted],
        },
        "monthly_activity": {
            "labels": [k for k, _ in monthly_sorted],
            "values": [v for _, v in monthly_sorted],
        },
        "top_skills": {
            "labels": [k for k, _ in top_skills],
            "values": [v for _, v in top_skills],
        },
        "category_distribution": {
            "labels": list(category_counter.keys()),
            "values": list(category_counter.values()),
        },
        "score_distribution": {
            "labels": list(buckets.keys()),
            "values": list(buckets.values()),
        },
        "processing_status": {
            "labels": ["Completed", "Queued", "Processing", "OCR Required", "Failed"],
            "values": [
                status_counts.get("completed", 0),
                status_counts.get("queued", 0),
                status_counts.get("processing", 0),
                status_counts.get("ocr_required", 0),
                status_counts.get("failed", 0),
            ],
        },
    }

    return render_template(
        "admin/overview.html",
        kpis={
            "total_candidates": total_candidates,
            "total_resumes": total_resumes,
            "completed": len(completed),
            "avg_score": avg_score,
            "failures": failures,
            "in_flight": in_flight,
            "sample_count": sample_count,
            "user_uploaded_count": user_uploaded_count,
        },
        charts=charts,
        recent_resumes=all_resumes[:6],
        recent_events=recent_events,
    )


@admin_bp.route("/candidates")
@login_required
@admin_required
def candidates():
    filtered, filters = _filter_admin_resumes(request.args)

    page = max(1, request.args.get("page", 1, type=int))
    per_page = 10
    total = len(filtered)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, total_pages)
    start = (page - 1) * per_page
    paginated = filtered[start : start + per_page]

    all_skills = Skill.query.filter_by(is_active=True).order_by(Skill.skill_name.asc()).all()

    return render_template(
        "admin/candidates.html",
        resumes=paginated,
        total_matches=total,
        page=page,
        total_pages=total_pages,
        filters=filters,
        all_skills=all_skills,
    )


@admin_bp.route("/candidates/<int:resume_id>")
@login_required
@admin_required
def candidate_detail(resume_id: int):
    resume = db.session.get(Resume, resume_id)
    if not resume:
        abort(404)
    events = resume.events.all()
    grouped_skills = resume.candidate.skills_by_category() if resume.candidate else {}
    return render_template(
        "admin/candidate_detail.html",
        resume=resume,
        events=events,
        grouped_skills=grouped_skills,
    )


@admin_bp.route("/resumes")
@login_required
@admin_required
def resumes():
    status = (request.args.get("status") or "").strip().lower()
    query = Resume.query.options(joinedload(Resume.owner), joinedload(Resume.score))
    if status in ("queued", "processing", "completed", "ocr_required", "failed"):
        query = query.filter_by(processing_status=status)
    items = query.order_by(Resume.uploaded_at.desc(), Resume.id.desc()).all()
    return render_template("admin/resumes.html", resumes=items, status=status)


@admin_bp.route("/resumes/<int:resume_id>/retry", methods=["POST"])
@login_required
@admin_required
def retry_job(resume_id: int):
    ok, msg = retry_resume_processing(current_app._get_current_object(), resume_id)
    flash(msg, "success" if ok else "warning")
    return redirect(request.referrer or url_for("admin.resumes"))


@admin_bp.route("/skills-analytics", methods=["GET", "POST"])
@login_required
@admin_required
def skills_analytics():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add_skill":
            name = (request.form.get("skill_name") or "").strip()
            cat = (request.form.get("skill_category") or "Other Technical Skills").strip()
            if cat not in SKILL_CATEGORIES:
                cat = "Other Technical Skills"
            if not name or len(name) > 80:
                flash("Skill name must be between 1 and 80 characters.", "danger")
            elif Skill.query.filter(Skill.skill_name.ilike(name)).first():
                flash(f"Skill '{name}' already exists in vocabulary.", "warning")
            else:
                db.session.add(Skill(skill_name=name, skill_category=cat, is_active=True))
                db.session.commit()
                flash(f"Added '{name}' ({cat}) to configurable skill vocabulary.", "success")
        elif action == "toggle_skill":
            skill_id = request.form.get("skill_id", type=int)
            sk = db.session.get(Skill, skill_id) if skill_id else None
            if sk:
                sk.is_active = not sk.is_active
                db.session.commit()
                flash(f"Skill '{sk.skill_name}' is now {'active' if sk.is_active else 'paused'}.", "info")
        return redirect(url_for("admin.skills_analytics"))

    skills = Skill.query.order_by(Skill.skill_category.asc(), Skill.skill_name.asc()).all()
    completed_resumes = Resume.query.filter_by(processing_status="completed").all()

    freq = Counter()
    cat_freq = Counter()
    for res in completed_resumes:
        if res.candidate:
            for sk in res.candidate.skills:
                freq[sk.skill_name] += 1
                cat_freq[sk.skill_category] += 1

    return render_template(
        "admin/skills_analytics.html",
        skills=skills,
        freq=freq,
        cat_freq=cat_freq,
        categories=SKILL_CATEGORIES,
        total_analyzed=len(completed_resumes),
    )


@admin_bp.route("/insights")
@login_required
@admin_required
def talent_insights():
    completed = (
        Resume.query.filter_by(processing_status="completed")
        .options(joinedload(Resume.candidate), joinedload(Resume.score))
        .all()
    )
    ranked = sorted(
        [r for r in completed if r.score],
        key=lambda r: r.score.overall_score,
        reverse=True,
    )
    avg_components = {"impact": 0.0, "brevity": 0.0, "style": 0.0, "soft_skills": 0.0}
    if ranked:
        n = len(ranked)
        avg_components = {
            "impact": round(sum(r.score.impact_score for r in ranked) / n, 1),
            "brevity": round(sum(r.score.brevity_score for r in ranked) / n, 1),
            "style": round(sum(r.score.style_score for r in ranked) / n, 1),
            "soft_skills": round(sum(r.score.soft_skills_score for r in ranked) / n, 1),
        }

    return render_template(
        "admin/insights.html",
        top_candidates=ranked[:10],
        avg_components=avg_components,
        total_scored=len(ranked),
    )


@admin_bp.route("/reports")
@login_required
@admin_required
def reports():
    all_skills = Skill.query.filter_by(is_active=True).order_by(Skill.skill_name.asc()).all()
    total_resumes = Resume.query.count()
    completed_count = Resume.query.filter_by(processing_status="completed").count()
    return render_template(
        "admin/reports.html",
        all_skills=all_skills,
        total_resumes=total_resumes,
        completed_count=completed_count,
    )


@admin_bp.route("/reports/export")
@login_required
@admin_required
def export_csv():
    mode = (request.args.get("mode") or "candidates").strip().lower()
    if mode not in ("candidates", "skills", "scores"):
        mode = "candidates"

    filtered, _ = _filter_admin_resumes(request.args)
    csv_text = export_candidates_csv(filtered, mode=mode)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")
    filename = f"talentai_{mode}_report_{stamp}.csv"

    return Response(
        csv_text,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@admin_bp.route("/users", methods=["GET", "POST"])
@login_required
@admin_required
def users():
    if request.method == "POST":
        user_id = request.form.get("user_id", type=int)
        action = request.form.get("action")
        target = db.session.get(User, user_id) if user_id else None
        if not target:
            flash("User not found.", "danger")
            return redirect(url_for("admin.users"))

        if target.id == current_user.id:
            flash("You cannot modify your own active role or status from this panel.", "warning")
            return redirect(url_for("admin.users"))

        if action == "toggle_active":
            target.is_active_account = not target.is_active_account
            db.session.commit()
            flash(
                f"Account '{target.username}' is now {'active' if target.is_active_account else 'disabled'}.",
                "info",
            )
        elif action == "toggle_role":
            target.role = "user" if target.role == "hr_admin" else "hr_admin"
            db.session.commit()
            flash(f"Updated role for '{target.username}' to {target.role}.", "success")
        return redirect(url_for("admin.users"))

    all_users = User.query.order_by(User.created_at.desc()).all()
    user_rows = [
        {"user": u, "resume_count": u.resumes.count()}
        for u in all_users
    ]
    return render_template("admin/users.html", user_rows=user_rows)


@admin_bp.route("/settings", methods=["GET", "POST"])
@login_required
@admin_required
def settings():
    if request.method == "POST":
        try:
            impact = float(request.form.get("weight_impact", 35))
            brevity = float(request.form.get("weight_brevity", 20))
            style = float(request.form.get("weight_style", 25))
            soft = float(request.form.get("weight_soft_skills", 20))
        except ValueError:
            flash("Weights must be numeric percentages.", "danger")
            return redirect(url_for("admin.settings"))

        total = round(impact + brevity + style + soft, 2)
        if any(w < 0 for w in (impact, brevity, style, soft)) or abs(total - 100.0) > 0.5:
            flash(f"Scoring weights must be non-negative and sum to 100% (currently {total}%).", "danger")
            return redirect(url_for("admin.settings"))

        payload = {
            "impact": round(impact / 100.0, 4),
            "brevity": round(brevity / 100.0, 4),
            "style": round(style / 100.0, 4),
            "soft_skills": round(soft / 100.0, 4),
        }
        setting = SystemSetting.query.filter_by(key="scoring_weights").first()
        if not setting:
            setting = SystemSetting(key="scoring_weights", value_json=json.dumps(payload))
            db.session.add(setting)
        else:
            setting.value_json = json.dumps(payload)
        db.session.commit()
        flash("Transparent scoring weights updated for future resume analyses.", "success")
        return redirect(url_for("admin.settings"))

    weights = get_scoring_weights()
    skills_count = Skill.query.filter_by(is_active=True).count()
    return render_template(
        "admin/settings.html",
        weights=weights,
        skills_count=skills_count,
        processing_mode=current_app.config.get("PROCESSING_MODE", "thread"),
    )

"""JSON API endpoints for live event polling, retries, and chart datasets."""

from flask import Blueprint, abort, current_app, jsonify
from flask_login import current_user, login_required

from extensions import db
from models import Resume
from services.event_pipeline import retry_resume_processing
from utils.security import admin_required

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _can_access_resume(resume: Resume) -> bool:
    return current_user.is_admin or resume.user_id == current_user.id


@api_bp.route("/resumes/<int:resume_id>/status", methods=["GET"])
@login_required
def resume_status(resume_id: int):
    resume = db.session.get(Resume, resume_id)
    if not resume:
        abort(404)
    if not _can_access_resume(resume):
        abort(403)

    events = [
        {
            "id": ev.id,
            "event_type": ev.event_type,
            "event_status": ev.event_status,
            "event_details": ev.event_details,
            "created_at": ev.created_at.isoformat() if ev.created_at else None,
        }
        for ev in resume.events.all()
    ]

    payload = {
        "resume_id": resume.id,
        "filename": resume.filename,
        "processing_status": resume.processing_status,
        "error_message": resume.error_message,
        "overall_score": resume.score.overall_score if resume.score else None,
        "events": events,
    }
    return jsonify(payload)


@api_bp.route("/resumes/<int:resume_id>/retry", methods=["POST"])
@login_required
def api_retry_resume(resume_id: int):
    resume = db.session.get(Resume, resume_id)
    if not resume:
        return jsonify({"ok": False, "message": "Resume not found."}), 404
    if not _can_access_resume(resume):
        return jsonify({"ok": False, "message": "Forbidden."}), 403

    ok, msg = retry_resume_processing(current_app._get_current_object(), resume.id)
    return jsonify({"ok": ok, "message": msg}), (200 if ok else 400)


@api_bp.route("/user/skills-chart", methods=["GET"])
@login_required
def user_skills_chart():
    resumes = Resume.query.filter_by(user_id=current_user.id, processing_status="completed").all()
    counts = {}
    for res in resumes:
        if res.candidate:
            for sk in res.candidate.skills:
                counts[sk.skill_name] = counts.get(sk.skill_name, 0) + 1
    sorted_items = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:10]
    return jsonify({
        "labels": [k for k, _ in sorted_items],
        "counts": [v for _, v in sorted_items],
    })


@api_bp.route("/admin/summary", methods=["GET"])
@login_required
@admin_required
def admin_summary():
    total = Resume.query.count()
    completed = Resume.query.filter_by(processing_status="completed").count()
    failed = Resume.query.filter(Resume.processing_status.in_(["failed", "ocr_required"])).count()
    queued = Resume.query.filter(Resume.processing_status.in_(["queued", "processing"])).count()
    return jsonify({
        "total_resumes": total,
        "completed": completed,
        "failed": failed,
        "queued": queued,
    })

"""Standard User Dashboard, Resume Upload, Analysis, and Profile routes."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required

from config import SKILL_CATEGORIES
from extensions import db
from models import Resume, User
from services.event_pipeline import dispatch_resume_processing, retry_resume_processing
from utils.report_generator import generate_analysis_report_html
from utils.security import rate_limit, sanitize_filename_for_header, validate_uploaded_file

user_bp = Blueprint("user", __name__)


def _require_resume_access(resume_id: int) -> Resume:
    resume = db.session.get(Resume, resume_id)
    if not resume:
        abort(404)
    if not (current_user.is_admin or resume.user_id == current_user.id):
        abort(403)
    return resume


@user_bp.route("/dashboard")
@login_required
def overview():
    resumes = (
        Resume.query.filter_by(user_id=current_user.id)
        .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
        .all()
    )
    total_resumes = len(resumes)
    completed_resumes = [r for r in resumes if r.processing_status == "completed"]
    analyzed_count = len(completed_resumes)
    in_progress_count = sum(1 for r in resumes if r.processing_status in ("queued", "processing"))
    issue_count = sum(1 for r in resumes if r.processing_status in ("failed", "ocr_required"))

    scores = [r.score.overall_score for r in completed_resumes if r.score]
    avg_score = round(sum(scores) / len(scores), 1) if scores else 0.0

    # Skill distribution across user's analyzed resumes
    skill_counts = {}
    for res in completed_resumes:
        if res.candidate:
            for sk in res.candidate.skills:
                skill_counts[sk.skill_name] = skill_counts.get(sk.skill_name, 0) + 1
    top_skills = sorted(skill_counts.items(), key=lambda x: x[1], reverse=True)[:8]

    # Score history for chart (chronological up to last 8)
    recent_scored = list(reversed([r for r in completed_resumes if r.score][:8]))
    score_trend = {
        "labels": [r.filename[:18] + ("…" if len(r.filename) > 18 else "") for r in recent_scored],
        "values": [r.score.overall_score for r in recent_scored],
    }

    return render_template(
        "user/overview.html",
        resumes=resumes[:6],
        kpis={
            "total": total_resumes,
            "analyzed": analyzed_count,
            "avg_score": avg_score,
            "in_progress": in_progress_count,
            "issues": issue_count,
        },
        skill_chart={
            "labels": [k for k, _ in top_skills],
            "counts": [v for _, v in top_skills],
        },
        score_trend=score_trend,
    )


@user_bp.route("/upload", methods=["GET", "POST"])
@login_required
@rate_limit(max_requests=20, window_seconds=60, scope="upload")
def upload_resume():
    if request.method == "POST":
        is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest" or (
            "application/json" in (request.headers.get("Accept") or "")
        )
        file = request.files.get("resume_file")
        valid, err_msg, meta = validate_uploaded_file(file)
        if not valid:
            if is_ajax:
                return jsonify({"ok": False, "error": err_msg}), 400
            flash(err_msg, "danger")
            return render_template("user/upload.html"), 400

        upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
        upload_dir.mkdir(parents=True, exist_ok=True)
        dest_path = upload_dir / meta["stored_filename"]
        file.save(str(dest_path))

        resume = Resume(
            user_id=current_user.id,
            filename=meta["original_filename"],
            stored_filename=meta["stored_filename"],
            file_path=str(dest_path),
            file_type=meta["file_type"],
            file_size=meta["file_size"],
            file_hash=meta["file_hash"],
            processing_status="queued",
            is_sample=False,
        )
        db.session.add(resume)
        db.session.commit()

        mode = dispatch_resume_processing(current_app._get_current_object(), resume.id)

        if is_ajax:
            return jsonify({
                "ok": True,
                "resume_id": resume.id,
                "filename": resume.filename,
                "mode": mode,
                "status_url": url_for("api.resume_status", resume_id=resume.id),
                "analysis_url": url_for("user.resume_analysis", resume_id=resume.id),
            }), 201

        flash("Resume uploaded and queued for processing.", "success")
        return redirect(url_for("user.resume_analysis", resume_id=resume.id))

    return render_template("user/upload.html")


@user_bp.route("/my-resumes")
@login_required
def my_resumes():
    q = (request.args.get("q") or "").strip().lower()
    status = (request.args.get("status") or "").strip().lower()

    query = Resume.query.filter_by(user_id=current_user.id)
    if status in ("queued", "processing", "completed", "ocr_required", "failed"):
        query = query.filter_by(processing_status=status)

    resumes = query.order_by(Resume.uploaded_at.desc(), Resume.id.desc()).all()
    if q:
        resumes = [
            r for r in resumes
            if q in r.filename.lower()
            or (r.candidate and r.candidate.name and q in r.candidate.name.lower())
        ]

    return render_template("user/my_resumes.html", resumes=resumes, q=q, status=status)


@user_bp.route("/analysis")
@login_required
def latest_analysis():
    latest = (
        Resume.query.filter_by(user_id=current_user.id)
        .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
        .first()
    )
    if latest:
        return redirect(url_for("user.resume_analysis", resume_id=latest.id))
    return render_template("user/analysis.html", resume=None, categories=SKILL_CATEGORIES)


@user_bp.route("/resumes/<int:resume_id>/analysis")
@login_required
def resume_analysis(resume_id: int):
    resume = _require_resume_access(resume_id)
    events = resume.events.all()
    grouped_skills = resume.candidate.skills_by_category() if resume.candidate else {}
    category_counts = {
        cat: len(grouped_skills.get(cat, []))
        for cat in SKILL_CATEGORIES
        if grouped_skills.get(cat)
    }
    return render_template(
        "user/analysis.html",
        resume=resume,
        events=events,
        grouped_skills=grouped_skills,
        category_counts=category_counts,
        categories=SKILL_CATEGORIES,
    )


@user_bp.route("/resumes/<int:resume_id>/download")
@login_required
def download_resume(resume_id: int):
    resume = _require_resume_access(resume_id)
    if not os.path.exists(resume.file_path):
        flash("Original resume file is no longer available on disk.", "warning")
        return redirect(url_for("user.resume_analysis", resume_id=resume.id))
    return send_file(
        resume.file_path,
        as_attachment=True,
        download_name=sanitize_filename_for_header(resume.filename),
    )


@user_bp.route("/resumes/<int:resume_id>/report")
@login_required
def download_report(resume_id: int):
    resume = _require_resume_access(resume_id)
    html_doc = generate_analysis_report_html(resume)
    safe_stem = sanitize_filename_for_header(Path(resume.filename).stem)
    return Response(
        html_doc,
        mimetype="text/html",
        headers={"Content-Disposition": f'attachment; filename="{safe_stem}_analysis_report.html"'},
    )


@user_bp.route("/resumes/<int:resume_id>/export-json")
@login_required
def export_candidate_json(resume_id: int):
    resume = _require_resume_access(resume_id)
    cand = resume.candidate
    score = resume.score
    payload = {
        "resume": {
            "id": resume.id,
            "filename": resume.filename,
            "file_type": resume.file_type,
            "status": resume.processing_status,
            "uploaded_at": resume.uploaded_at.isoformat() if resume.uploaded_at else None,
        },
        "candidate": {
            "name": cand.name if cand else None,
            "email": cand.email if cand else None,
            "phone": cand.phone if cand else None,
            "extraction_confidence": cand.confidence if cand else {},
            "skills_by_category": cand.skills_by_category() if cand else {},
        },
        "scores": {
            "overall": score.overall_score if score else None,
            "impact": score.impact_score if score else None,
            "brevity": score.brevity_score if score else None,
            "style": score.style_score if score else None,
            "soft_skills": score.soft_skills_score if score else None,
            "weights": score.weights if score else {},
            "explanation": score.explanation if score else {},
        },
    }
    safe_stem = sanitize_filename_for_header(Path(resume.filename).stem)
    return Response(
        json.dumps(payload, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": f'attachment; filename="{safe_stem}_candidate_details.json"'},
    )


@user_bp.route("/resumes/<int:resume_id>/retry", methods=["POST"])
@login_required
def retry_resume(resume_id: int):
    resume = _require_resume_access(resume_id)
    ok, msg = retry_resume_processing(current_app._get_current_object(), resume.id)
    flash(msg, "success" if ok else "warning")
    return redirect(request.referrer or url_for("user.resume_analysis", resume_id=resume.id))


@user_bp.route("/resumes/<int:resume_id>/delete", methods=["POST"])
@login_required
def delete_resume(resume_id: int):
    resume = _require_resume_access(resume_id)
    file_path = resume.file_path
    db.session.delete(resume)
    db.session.commit()
    if file_path and os.path.exists(file_path):
        try:
            os.remove(file_path)
        except OSError:
            pass
    flash("Resume and its extracted analysis data have been permanently deleted.", "info")
    if current_user.is_admin and request.form.get("redirect_to") == "admin":
        return redirect(url_for("admin.resumes"))
    return redirect(url_for("user.my_resumes"))


@user_bp.route("/profile", methods=["GET", "POST"])
@user_bp.route("/settings", methods=["GET", "POST"])
@login_required
def profile():
    active_tab = "settings" if request.path.endswith("/settings") else "profile"
    if request.method == "POST":
        action = request.form.get("action")
        if action == "update_profile":
            full_name = (request.form.get("full_name") or "").strip()
            email = (request.form.get("email") or "").strip().lower()
            if not email or not re.match(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$", email):
                flash("Please enter a valid email address.", "danger")
                return redirect(url_for("user.profile"))
            existing = User.query.filter(User.email == email, User.id != current_user.id).first()
            if existing:
                flash("That email address is already registered to another user.", "danger")
                return redirect(url_for("user.profile"))
            current_user.full_name = full_name or current_user.username
            current_user.email = email
            db.session.commit()
            flash("Profile details updated.", "success")
        elif action == "change_password":
            curr_pw = request.form.get("current_password") or ""
            new_pw = request.form.get("new_password") or ""
            conf_pw = request.form.get("confirm_password") or ""
            if not current_user.check_password(curr_pw):
                flash("Current password is incorrect.", "danger")
            elif len(new_pw) < 8:
                flash("New password must be at least 8 characters.", "danger")
            elif new_pw != conf_pw:
                flash("New passwords do not match.", "danger")
            else:
                current_user.set_password(new_pw)
                db.session.commit()
                flash("Password updated securely.", "success")
        elif action == "purge_resumes":
            own_resumes = Resume.query.filter_by(user_id=current_user.id).all()
            count = len(own_resumes)
            for res in own_resumes:
                fp = res.file_path
                db.session.delete(res)
                if fp and os.path.exists(fp):
                    try:
                        os.remove(fp)
                    except OSError:
                        pass
            db.session.commit()
            flash(f"Removed {count} resume record(s) and associated files under data retention control.", "info")
        return redirect(url_for("user.profile"))

    resume_count = Resume.query.filter_by(user_id=current_user.id).count()
    return render_template("user/profile.html", active_tab=active_tab, resume_count=resume_count)

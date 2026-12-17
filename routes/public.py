"""Public marketing, documentation, services, contact, and landing page routes."""

import re
from flask import Blueprint, flash, redirect, render_template, request, url_for
from models import Candidate, Resume, Skill

public_bp = Blueprint("public", __name__)
CONTACT_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


@public_bp.route("/")
def home():
    # Live platform counts if records exist, plus clearly labeled illustrative demo benchmarks
    live_resumes = Resume.query.filter_by(processing_status="completed").count()
    live_candidates = Candidate.query.count()
    active_skills = Skill.query.filter_by(is_active=True).count() or 24

    demo_stats = {
        "resumes_analyzed": {"value": 12840, "label": "Resumes Analyzed", "is_demo": True},
        "skills_identified": {"value": 94600, "label": "Skills Identified", "is_demo": True},
        "candidates_evaluated": {"value": 11420, "label": "Candidates Evaluated", "is_demo": True},
        "processing_accuracy": {"value": 96.4, "suffix": "%", "label": "Extraction Reliability", "is_demo": True},
    }
    return render_template(
        "public/home.html",
        demo_stats=demo_stats,
        live_counts={
            "resumes": live_resumes,
            "candidates": live_candidates,
            "skills_vocab": active_skills,
        },
    )


@public_bp.route("/features")
def features():
    return render_template("public/features.html")


@public_bp.route("/services")
def services():
    return render_template("public/services.html")


@public_bp.route("/how-it-works")
def how_it_works():
    return render_template("public/how_it_works.html")


@public_bp.route("/pricing")
def pricing():
    return render_template("public/pricing.html")


@public_bp.route("/about")
def about():
    return render_template("public/about.html")


@public_bp.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip()
        subject = (request.form.get("subject") or "").strip()
        message = (request.form.get("message") or "").strip()
        if not name or not email or not CONTACT_EMAIL_RE.match(email) or not message:
            flash("Please provide a valid name, email address, and message.", "danger")
            return render_template("public/contact.html"), 400
        flash(f"Thank you, {name}! Your inquiry regarding '{subject or 'TalentAI'}' has been received.", "success")
        return redirect(url_for("public.contact"))
    return render_template("public/contact.html")

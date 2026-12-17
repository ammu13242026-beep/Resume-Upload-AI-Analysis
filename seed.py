"""Database seeding utilities: 24 technical skills, default weights, and optional demo records."""

import json
import os
from pathlib import Path
import shutil
import uuid

from config import DEFAULT_SCORING_WEIGHTS, DEFAULT_TECHNICAL_SKILLS
from extensions import db
from models import Resume, Skill, SystemSetting, User
from services.event_pipeline import process_resume_job, record_event


def seed_core_vocabulary_and_settings() -> None:
    """Ensure the 24 default technical skills and default scoring weights exist."""
    existing_names = {s.skill_name.lower() for s in Skill.query.all()}
    added = 0
    for item in DEFAULT_TECHNICAL_SKILLS:
        if item["skill_name"].lower() not in existing_names:
            db.session.add(
                Skill(
                    skill_name=item["skill_name"],
                    skill_category=item["skill_category"],
                    is_active=True,
                )
            )
            added += 1

    if not SystemSetting.query.filter_by(key="scoring_weights").first():
        db.session.add(
            SystemSetting(
                key="scoring_weights",
                value_json=json.dumps(DEFAULT_SCORING_WEIGHTS),
            )
        )

    if added or db.session.new:
        db.session.commit()


def seed_demo_users_and_resumes(app) -> None:
    """Create demo HR Admin + Standard User accounts and process sample resumes once if empty."""
    seed_core_vocabulary_and_settings()

    admin_email = os.environ.get("DEMO_ADMIN_EMAIL", "hr.admin@talentai.local").lower()
    admin_pw = os.environ.get("DEMO_ADMIN_PASSWORD", "AdminPass123!")
    user_email = os.environ.get("DEMO_USER_EMAIL", "candidate@talentai.local").lower()
    user_pw = os.environ.get("DEMO_USER_PASSWORD", "CandidatePass123!")

    admin_user = User.query.filter_by(email=admin_email).first()
    if not admin_user:
        admin_user = User(
            username="hr_admin",
            email=admin_email,
            full_name="Elena Vance (HR Admin)",
            role="hr_admin",
            is_active_account=True,
        )
        admin_user.set_password(admin_pw)
        db.session.add(admin_user)

    std_user = User.query.filter_by(email=user_email).first()
    if not std_user:
        std_user = User(
            username="alex_candidate",
            email=user_email,
            full_name="Alex Rivera",
            role="user",
            is_active_account=True,
        )
        std_user.set_password(user_pw)
        db.session.add(std_user)

    db.session.commit()

    # Only seed sample resumes if no resumes exist yet
    if Resume.query.count() == 0:
        sample_dir = Path(app.root_path) / "sample_resumes"
        upload_dir = Path(app.config["UPLOAD_FOLDER"])
        upload_dir.mkdir(parents=True, exist_ok=True)

        if sample_dir.exists():
            sample_files = sorted(
                p for p in sample_dir.iterdir()
                if p.is_file() and p.suffix.lower() in (".pdf", ".docx", ".txt") and "scanned" not in p.name.lower()
            )
            for idx, src in enumerate(sample_files[:4]):
                ext = src.suffix.lstrip(".").lower()
                stored_name = f"{uuid.uuid4().hex}.{ext}"
                dest = upload_dir / stored_name
                shutil.copy2(src, dest)
                owner_id = std_user.id if idx < 2 else admin_user.id
                resume = Resume(
                    user_id=owner_id,
                    filename=src.name,
                    stored_filename=stored_name,
                    file_path=str(dest),
                    file_type=ext,
                    file_size=dest.stat().st_size,
                    processing_status="queued",
                    is_sample=True,
                )
                db.session.add(resume)
                db.session.commit()
                record_event(resume.id, "resume.uploaded", "success", "Sample resume seeded for platform demo.")
                process_resume_job(resume.id, simulate_step_delay=0.0)

"""Relational database models for TalentAI."""

from datetime import datetime, timezone
import json
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db, login_manager


def utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(120), nullable=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user", index=True)  # 'user' or 'hr_admin'
    is_active_account = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    resumes = db.relationship(
        "Resume",
        backref="owner",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self) -> bool:
        return self.role == "hr_admin"

    @property
    def is_active(self) -> bool:
        return bool(self.is_active_account)

    @property
    def display_name(self) -> str:
        return self.full_name or self.username

    def __repr__(self) -> str:
        return f"<User {self.username} ({self.role})>"


@login_manager.user_loader
def load_user(user_id: str):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


class Resume(db.Model):
    __tablename__ = "resumes"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False, unique=True)
    file_path = db.Column(db.String(512), nullable=False)
    file_type = db.Column(db.String(16), nullable=False, index=True)
    file_size = db.Column(db.Integer, nullable=False, default=0)
    file_hash = db.Column(db.String(64), nullable=True, index=True)
    extracted_text = db.Column(db.Text, nullable=True)
    processing_status = db.Column(
        db.String(32), nullable=False, default="queued", index=True
    )  # queued, processing, completed, ocr_required, failed
    error_message = db.Column(db.Text, nullable=True)
    is_sample = db.Column(db.Boolean, nullable=False, default=False)
    uploaded_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    processed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    candidate = db.relationship(
        "Candidate",
        backref="resume",
        uselist=False,
        cascade="all, delete-orphan",
    )
    score = db.relationship(
        "ResumeScore",
        backref="resume",
        uselist=False,
        cascade="all, delete-orphan",
    )
    events = db.relationship(
        "ProcessingEvent",
        backref="resume",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="ProcessingEvent.created_at.asc(), ProcessingEvent.id.asc()",
    )

    __table_args__ = (
        db.CheckConstraint(
            "processing_status IN ('queued', 'processing', 'completed', 'ocr_required', 'failed')",
            name="ck_resumes_status",
        ),
    )

    def __repr__(self) -> str:
        return f"<Resume {self.id} {self.filename} [{self.processing_status}]>"


class Candidate(db.Model):
    __tablename__ = "candidates"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer, db.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    name = db.Column(db.String(160), nullable=True, index=True)
    email = db.Column(db.String(160), nullable=True, index=True)
    phone = db.Column(db.String(64), nullable=True)
    confidence_json = db.Column(db.Text, nullable=True)

    candidate_skills = db.relationship(
        "CandidateSkill",
        backref="candidate",
        lazy="joined",
        cascade="all, delete-orphan",
    )

    @property
    def confidence(self) -> dict:
        if not self.confidence_json:
            return {}
        try:
            return json.loads(self.confidence_json)
        except json.JSONDecodeError:
            return {}

    @property
    def skills(self):
        return [cs.skill for cs in self.candidate_skills if cs.skill is not None]

    def skills_by_category(self) -> dict:
        grouped = {}
        for cs in self.candidate_skills:
            if cs.skill:
                grouped.setdefault(cs.skill.skill_category, []).append(cs.skill.skill_name)
        return grouped

    def __repr__(self) -> str:
        return f"<Candidate {self.name or 'Unknown'} (resume={self.resume_id})>"


class Skill(db.Model):
    __tablename__ = "skills"

    id = db.Column(db.Integer, primary_key=True)
    skill_name = db.Column(db.String(80), unique=True, nullable=False, index=True)
    skill_category = db.Column(db.String(80), nullable=False, index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    candidate_links = db.relationship(
        "CandidateSkill",
        backref="skill",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Skill {self.skill_name} ({self.skill_category})>"


class CandidateSkill(db.Model):
    __tablename__ = "candidate_skills"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(
        db.Integer, db.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    skill_id = db.Column(
        db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True
    )

    __table_args__ = (
        db.UniqueConstraint("candidate_id", "skill_id", name="uq_candidate_skill"),
    )


class ResumeScore(db.Model):
    __tablename__ = "resume_scores"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer, db.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    impact_score = db.Column(db.Float, nullable=False, default=0.0)
    brevity_score = db.Column(db.Float, nullable=False, default=0.0)
    style_score = db.Column(db.Float, nullable=False, default=0.0)
    soft_skills_score = db.Column(db.Float, nullable=False, default=0.0)
    overall_score = db.Column(db.Float, nullable=False, default=0.0, index=True)
    weights_json = db.Column(db.Text, nullable=True)
    explanation_json = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    @property
    def weights(self) -> dict:
        if not self.weights_json:
            return {"impact": 0.35, "brevity": 0.20, "style": 0.25, "soft_skills": 0.20}
        try:
            return json.loads(self.weights_json)
        except json.JSONDecodeError:
            return {"impact": 0.35, "brevity": 0.20, "style": 0.25, "soft_skills": 0.20}

    @property
    def explanation(self) -> dict:
        if not self.explanation_json:
            return {}
        try:
            return json.loads(self.explanation_json)
        except json.JSONDecodeError:
            return {}


class ProcessingEvent(db.Model):
    __tablename__ = "processing_events"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer, db.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type = db.Column(db.String(64), nullable=False, index=True)
    event_status = db.Column(db.String(24), nullable=False, default="success")
    event_details = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    def __repr__(self) -> str:
        return f"<ProcessingEvent {self.event_type} [{self.event_status}]>"


class SystemSetting(db.Model):
    __tablename__ = "system_settings"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(80), unique=True, nullable=False, index=True)
    value_json = db.Column(db.Text, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    @property
    def value(self):
        try:
            return json.loads(self.value_json)
        except json.JSONDecodeError:
            return None

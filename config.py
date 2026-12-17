"""Application configuration, skill vocabulary defaults, and scoring weights."""

import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


DEFAULT_TECHNICAL_SKILLS = [
    # Programming Languages (7 + HTML/CSS = 9 or keep HTML/CSS in Other/Web; let's categorize cleanly)
    {"skill_name": "Python", "skill_category": "Programming Languages"},
    {"skill_name": "Java", "skill_category": "Programming Languages"},
    {"skill_name": "JavaScript", "skill_category": "Programming Languages"},
    {"skill_name": "C", "skill_category": "Programming Languages"},
    {"skill_name": "C++", "skill_category": "Programming Languages"},
    {"skill_name": "C#", "skill_category": "Programming Languages"},
    {"skill_name": "PHP", "skill_category": "Programming Languages"},
    {"skill_name": "HTML", "skill_category": "Other Technical Skills"},
    {"skill_name": "CSS", "skill_category": "Other Technical Skills"},
    # Frameworks (5)
    {"skill_name": "React", "skill_category": "Frameworks"},
    {"skill_name": "Angular", "skill_category": "Frameworks"},
    {"skill_name": "Node.js", "skill_category": "Frameworks"},
    {"skill_name": "Flask", "skill_category": "Frameworks"},
    {"skill_name": "Django", "skill_category": "Frameworks"},
    # Databases (4)
    {"skill_name": "SQL", "skill_category": "Databases"},
    {"skill_name": "MySQL", "skill_category": "Databases"},
    {"skill_name": "PostgreSQL", "skill_category": "Databases"},
    {"skill_name": "MongoDB", "skill_category": "Databases"},
    # Cloud Technologies (2)
    {"skill_name": "AWS", "skill_category": "Cloud Technologies"},
    {"skill_name": "Azure", "skill_category": "Cloud Technologies"},
    # Development Tools (3)
    {"skill_name": "Docker", "skill_category": "Development Tools"},
    {"skill_name": "Kubernetes", "skill_category": "Development Tools"},
    {"skill_name": "Git", "skill_category": "Development Tools"},
    # Other Technical Skills (1 + HTML/CSS = 3)
    {"skill_name": "Machine Learning", "skill_category": "Other Technical Skills"},
]

SKILL_CATEGORIES = [
    "Programming Languages",
    "Frameworks",
    "Databases",
    "Cloud Technologies",
    "Development Tools",
    "Other Technical Skills",
]

DEFAULT_SCORING_WEIGHTS = {
    "impact": 0.35,
    "brevity": 0.20,
    "style": 0.25,
    "soft_skills": 0.20,
}


class Config:
    """Base configuration shared across environments."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-talentai-secret-change-in-production")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{(BASE_DIR / 'instance' / 'talentai.db').as_posix()}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_UPLOAD_SIZE_BYTES", 5 * 1024 * 1024))
    ALLOWED_EXTENSIONS = {"pdf", "docx", "txt"}

    _upload_env = os.environ.get("UPLOAD_FOLDER", "instance/uploads")
    UPLOAD_FOLDER = (
        str(Path(_upload_env))
        if Path(_upload_env).is_absolute()
        else str(BASE_DIR / _upload_env)
    )

    PROCESSING_MODE = os.environ.get("PROCESSING_MODE", "thread").lower()
    CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
    CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")

    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
    REMEMBER_COOKIE_DURATION = timedelta(days=7)
    REMEMBER_COOKIE_HTTPONLY = True

    RATE_LIMIT_ENABLED = os.environ.get("RATE_LIMIT_ENABLED", "true").lower() == "true"
    SEED_DEMO_DATA = os.environ.get("SEED_DEMO_DATA", "true").lower() == "true"


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    RATE_LIMIT_ENABLED = False
    PROCESSING_MODE = "sync"
    SEED_DEMO_DATA = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}

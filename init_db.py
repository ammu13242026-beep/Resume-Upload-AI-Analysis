"""Standalone database initialization script for TalentAI."""

from dotenv import load_dotenv

load_dotenv()

from app import create_app
from extensions import db
from seed import seed_core_vocabulary_and_settings, seed_demo_users_and_resumes


def init_database(with_demo: bool = True):
    app = create_app("development")
    with app.app_context():
        db.create_all()
        seed_core_vocabulary_and_settings()
        if with_demo:
            seed_demo_users_and_resumes(app)
        print("TalentAI database initialized successfully.")


if __name__ == "__main__":
    init_database(with_demo=True)

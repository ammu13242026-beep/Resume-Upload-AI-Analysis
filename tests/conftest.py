"""Shared pytest fixtures for TalentAI unit and integration tests."""

from pathlib import Path
import sys
import tempfile

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from extensions import db
from models import User
from seed import seed_core_vocabulary_and_settings


@pytest.fixture()
def app():
    tmp_dir = tempfile.TemporaryDirectory()
    app = create_app("testing")
    app.config["UPLOAD_FOLDER"] = tmp_dir.name

    with app.app_context():
        db.drop_all()
        db.create_all()
        seed_core_vocabulary_and_settings()

        admin = User(
            username="admin_tester",
            email="admin@test.local",
            full_name="Admin Tester",
            role="hr_admin",
            is_active_account=True,
        )
        admin.set_password("AdminSecret123!")

        user1 = User(
            username="alice_user",
            email="alice@test.local",
            full_name="Alice User",
            role="user",
            is_active_account=True,
        )
        user1.set_password("UserSecret123!")

        user2 = User(
            username="bob_user",
            email="bob@test.local",
            full_name="Bob User",
            role="user",
            is_active_account=True,
        )
        user2.set_password("BobSecret123!")

        db.session.add_all([admin, user1, user2])
        db.session.commit()

    yield app
    tmp_dir.cleanup()


@pytest.fixture()
def client(app):
    return app.test_client()


def login_as(client, identifier: str, password: str):
    return client.post(
        "/login",
        data={"identifier": identifier, "password": password},
        follow_redirects=True,
    )

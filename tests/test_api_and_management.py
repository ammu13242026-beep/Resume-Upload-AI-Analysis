"""Tests for JSON APIs, security headers, profile settings, and admin user/skill management."""

import io
from pathlib import Path

from tests.conftest import login_as

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "sample_resumes"


def test_security_headers_and_contact_validation(client):
    home = client.get("/")
    assert home.status_code == 200
    assert home.headers.get("X-Content-Type-Options") == "nosniff"
    assert home.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert home.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"

    bad_contact = client.post(
        "/contact",
        data={"name": "Sam", "email": "not-an-email", "message": "Hi"},
    )
    assert bad_contact.status_code == 400
    assert b"valid name, email address" in bad_contact.data


def test_api_endpoints_and_user_profile_updates(client):
    login_as(client, "alice@test.local", "UserSecret123!")

    # Upload a resume so user skills chart returns real extracted skills
    with open(SAMPLES_DIR / "elena_gomez_resume.txt", "rb") as f:
        up = client.post(
            "/upload",
            data={"resume_file": (io.BytesIO(f.read()), "elena_gomez_resume.txt")},
            content_type="multipart/form-data",
            headers={"Accept": "application/json"},
        )
    assert up.status_code == 201

    skills_api = client.get("/api/user/skills-chart")
    assert skills_api.status_code == 200
    data = skills_api.get_json()
    assert "React" in data["labels"]

    # Standard user blocked from admin summary API
    assert client.get("/api/admin/summary").status_code == 403

    # Profile update & password change
    prof_resp = client.post(
        "/profile",
        data={"action": "update_profile", "full_name": "Alice Updated", "email": "alice@test.local"},
        follow_redirects=True,
    )
    assert prof_resp.status_code == 200
    assert b"Profile details updated" in prof_resp.data

    pw_resp = client.post(
        "/profile",
        data={
            "action": "change_password",
            "current_password": "UserSecret123!",
            "new_password": "NewUserSecret456!",
            "confirm_password": "NewUserSecret456!",
        },
        follow_redirects=True,
    )
    assert b"Password updated securely" in pw_resp.data


def test_admin_summary_api_skill_vocab_and_user_management(client):
    login_as(client, "admin@test.local", "AdminSecret123!")

    summary = client.get("/api/admin/summary")
    assert summary.status_code == 200
    assert summary.get_json()["total_resumes"] == 0

    # Add custom technical skill to configurable vocabulary
    add_sk = client.post(
        "/admin/skills-analytics",
        data={"action": "add_skill", "skill_name": "TypeScript", "skill_category": "Programming Languages"},
        follow_redirects=True,
    )
    assert add_sk.status_code == 200
    assert b"TypeScript" in add_sk.data

    # User management: toggle standard user role/status
    users_page = client.get("/admin/users")
    assert users_page.status_code == 200
    toggle_resp = client.post(
        "/admin/users",
        data={"user_id": "2", "action": "toggle_active"},
        follow_redirects=True,
    )
    assert toggle_resp.status_code == 200
    assert b"is now disabled" in toggle_resp.data

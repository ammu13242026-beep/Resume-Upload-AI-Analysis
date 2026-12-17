"""Tests for authentication, password hashing, and role-based access control (RBAC)."""

from tests.conftest import login_as


def test_public_pages_render_and_404(client):
    for route in ["/", "/features", "/services", "/how-it-works", "/pricing", "/about", "/contact", "/login", "/register"]:
        resp = client.get(route)
        assert resp.status_code == 200, f"Expected 200 on {route}"
    contact_post = client.post(
        "/contact",
        data={"name": "Sam", "email": "sam@example.com", "subject": "Demo", "message": "Hello TalentAI"},
        follow_redirects=True,
    )
    assert contact_post.status_code == 200
    assert b"Thank you, Sam!" in contact_post.data
    resp_404 = client.get("/this-page-does-not-exist")
    assert resp_404.status_code == 404


def test_registration_login_and_logout(client):
    # Register new standard user
    resp = client.post(
        "/register",
        data={
            "full_name": "Clara Dev",
            "username": "clara_dev",
            "email": "clara@example.com",
            "password": "StrongPassword99!",
            "confirm_password": "StrongPassword99!",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Account created successfully" in resp.data

    # Standard user cannot access HR admin routes
    admin_resp = client.get("/admin/")
    assert admin_resp.status_code == 403

    # Logout and log back in
    client.post("/logout", follow_redirects=True)
    dash_redirect = client.get("/dashboard", follow_redirects=False)
    assert dash_redirect.status_code == 302
    assert "/login" in dash_redirect.location

    login_resp = login_as(client, "clara@example.com", "StrongPassword99!")
    assert b"Welcome back, Clara Dev!" in login_resp.data


def test_user_cannot_access_other_users_resume_or_admin_exports(app, client):
    sample_txt = b"Alice Candidate\nalice.cand@example.com\n+1 555-222-3333\nSkills: Python, Flask, SQL\n- Built APIs boosting speed by 25%."

    login_as(client, "alice@test.local", "UserSecret123!")
    up = client.post(
        "/upload",
        data={"resume_file": (open_bytes(sample_txt), "alice_cv.txt")},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert up.status_code == 302
    analysis_loc = up.location

    # Logout Alice, login as Bob
    client.post("/logout")
    login_as(client, "bob@test.local", "BobSecret123!")

    # Bob must get 403 trying to view Alice's analysis or download or export CSV
    assert client.get(analysis_loc).status_code == 403
    assert client.get("/resumes/1/download").status_code == 403
    assert client.get("/api/resumes/1/status").status_code == 403
    assert client.get("/admin/reports/export").status_code == 403

    # HR Admin CAN inspect Alice's resume
    client.post("/logout")
    login_as(client, "admin@test.local", "AdminSecret123!")
    assert client.get("/admin/candidates/1").status_code == 200


def open_bytes(data: bytes):
    import io
    return io.BytesIO(data)

"""Integration tests for HR Admin dashboard, candidate filters, settings, and safe CSV export."""

import io
from pathlib import Path

from services.csv_exporter import sanitize_csv_cell
from tests.conftest import login_as

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "sample_resumes"


def test_csv_formula_injection_sanitization():
    assert sanitize_csv_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert sanitize_csv_cell("+12345") == "'+12345"
    assert sanitize_csv_cell("-SUM(A1:A2)") == "'-SUM(A1:A2)"
    assert sanitize_csv_cell("@evil") == "'@evil"
    assert sanitize_csv_cell("Normal Name") == "Normal Name"


def test_admin_candidate_search_filters_and_csv_exports(client):
    # Upload two different resumes as Alice and Bob
    login_as(client, "alice@test.local", "UserSecret123!")
    with open(SAMPLES_DIR / "maya_lin_resume.pdf", "rb") as f:
        client.post(
            "/upload",
            data={"resume_file": (io.BytesIO(f.read()), "maya_lin_resume.pdf")},
            content_type="multipart/form-data",
        )
    client.post("/logout")

    login_as(client, "bob@test.local", "BobSecret123!")
    with open(SAMPLES_DIR / "jordan_patel_resume.docx", "rb") as f:
        client.post(
            "/upload",
            data={"resume_file": (io.BytesIO(f.read()), "jordan_patel_resume.docx")},
            content_type="multipart/form-data",
        )
    client.post("/logout")

    # Login as HR Admin
    login_as(client, "admin@test.local", "AdminSecret123!")

    # Admin overview & insights & skills pages
    for url in ["/admin/", "/admin/candidates", "/admin/resumes", "/admin/skills-analytics", "/admin/insights", "/admin/reports", "/admin/users", "/admin/settings"]:
        assert client.get(url).status_code == 200

    # Filter by name = Maya
    maya_page = client.get("/admin/candidates?name=Maya")
    maya_tbody = maya_page.data.split(b"<tbody>")[1].split(b"</tbody>")[0]
    assert b"Maya Lin" in maya_tbody
    assert b"Jordan Patel" not in maya_tbody

    # Filter by skill = Azure (Jordan has Azure, Maya does not)
    azure_page = client.get("/admin/candidates?skill=Azure")
    azure_tbody = azure_page.data.split(b"<tbody>")[1].split(b"</tbody>")[0]
    assert b"Jordan Patel" in azure_tbody
    assert b"Maya Lin" not in azure_tbody

    # Export filtered CSV
    csv_resp = client.get("/admin/reports/export?mode=candidates&skill=Azure")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.content_type
    body = csv_resp.data.decode("utf-8")
    assert "Candidate Name,Email,Phone,Skills,Impact Score,Brevity Score,Style Score,Soft Skills Score,Overall Score,Upload Date,Processing Status" in body
    assert "Jordan Patel" in body
    assert "Maya Lin" not in body

    # Export skills mode
    skills_csv = client.get("/admin/reports/export?mode=skills")
    assert skills_csv.status_code == 200
    assert "Skill Category" in skills_csv.data.decode("utf-8")

    # Update scoring weights (must validate sum = 100)
    bad_wt = client.post(
        "/admin/settings",
        data={"weight_impact": "50", "weight_brevity": "50", "weight_style": "10", "weight_soft_skills": "10"},
        follow_redirects=True,
    )
    assert b"must be non-negative and sum to 100%" in bad_wt.data

    good_wt = client.post(
        "/admin/settings",
        data={"weight_impact": "40", "weight_brevity": "20", "weight_style": "20", "weight_soft_skills": "20"},
        follow_redirects=True,
    )
    assert b"Transparent scoring weights updated" in good_wt.data

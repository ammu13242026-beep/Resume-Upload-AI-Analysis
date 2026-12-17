"""Integration tests for resume upload validation, event pipeline, retries, and user pages."""

import io
from pathlib import Path

from models import ProcessingEvent, Resume
from services.event_pipeline import process_resume_job
from tests.conftest import login_as

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "sample_resumes"


def test_upload_validation_rejects_invalid_and_spoofed_files(client):
    login_as(client, "alice@test.local", "UserSecret123!")

    # Disallowed extension
    r1 = client.post(
        "/upload",
        data={"resume_file": (io.BytesIO(b"hello"), "malware.exe")},
        content_type="multipart/form-data",
        headers={"Accept": "application/json"},
    )
    assert r1.status_code == 400
    assert r1.get_json()["ok"] is False

    # Empty file
    r2 = client.post(
        "/upload",
        data={"resume_file": (io.BytesIO(b""), "empty.txt")},
        content_type="multipart/form-data",
        headers={"Accept": "application/json"},
    )
    assert r2.status_code == 400

    # Spoofed PDF header
    r3 = client.post(
        "/upload",
        data={"resume_file": (io.BytesIO(b"NOT_A_REAL_PDF"), "fake.pdf")},
        content_type="multipart/form-data",
        headers={"Accept": "application/json"},
    )
    assert r3.status_code == 400
    assert "not a valid PDF" in r3.get_json()["error"]


def test_pdf_docx_scanned_pipeline_events_and_deletion(app, client):
    login_as(client, "alice@test.local", "UserSecret123!")

    # 1. Valid PDF upload via AJAX endpoint
    with open(SAMPLES_DIR / "maya_lin_resume.pdf", "rb") as f:
        resp = client.post(
            "/upload",
            data={"resume_file": (io.BytesIO(f.read()), "maya_lin_resume.pdf")},
            content_type="multipart/form-data",
            headers={"Accept": "application/json"},
        )
    assert resp.status_code == 201
    payload = resp.get_json()
    resume_id = payload["resume_id"]

    # Check status API and events
    status_resp = client.get(f"/api/resumes/{resume_id}/status").get_json()
    assert status_resp["processing_status"] == "completed"
    event_types = [e["event_type"] for e in status_resp["events"]]
    assert "resume.uploaded" in event_types
    assert "resume.validation.completed" in event_types
    assert "resume.text.extracted" in event_types
    assert "candidate.profile.extracted" in event_types
    assert "candidate.skills.identified" in event_types
    assert "resume.scoring.completed" in event_types

    # Duplicate processing prevention check
    with app.app_context():
        count_before = ProcessingEvent.query.filter_by(resume_id=resume_id).count()
        assert process_resume_job(resume_id) is True
        count_after = ProcessingEvent.query.filter_by(resume_id=resume_id).count()
        assert count_before == count_after

    # Download report & JSON export
    rep = client.get(f"/resumes/{resume_id}/report")
    assert rep.status_code == 200
    assert b"TalentAI" in rep.data

    # User dashboard & analysis page render cleanly after scored resume exists
    assert client.get("/dashboard").status_code == 200
    assert client.get(f"/resumes/{resume_id}/analysis").status_code == 200
    assert client.get("/my-resumes").status_code == 200
    assert client.get("/profile").status_code == 200

    js = client.get(f"/resumes/{resume_id}/export-json")
    assert js.status_code == 200
    assert b"Maya Lin" in js.data

    # 2. Scanned PDF handled gracefully
    with open(SAMPLES_DIR / "scanned_no_text_sample.pdf", "rb") as f:
        scanned_resp = client.post(
            "/upload",
            data={"resume_file": (io.BytesIO(f.read()), "scanned_no_text_sample.pdf")},
            content_type="multipart/form-data",
            headers={"Accept": "application/json"},
        )
    assert scanned_resp.status_code == 201
    scanned_id = scanned_resp.get_json()["resume_id"]
    scanned_status = client.get(f"/api/resumes/{scanned_id}/status").get_json()
    assert scanned_status["processing_status"] == "ocr_required"
    assert "OCR" in scanned_status["error_message"]

    # Retry works (still triggers ocr_required cleanly without crashing)
    retry_resp = client.post(f"/api/resumes/{scanned_id}/retry")
    assert retry_resp.status_code == 200

    # Delete own resume
    del_resp = client.post(f"/resumes/{scanned_id}/delete", follow_redirects=True)
    assert del_resp.status_code == 200
    with app.app_context():
        assert app.extensions["sqlalchemy"].session.get(Resume, scanned_id) is None

"""Event-driven resume processing pipeline with thread queue, sync, and Celery support."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import logging
import os
import threading
import time

from config import DEFAULT_SCORING_WEIGHTS, DEFAULT_TECHNICAL_SKILLS
from extensions import db
from models import (
    Candidate,
    CandidateSkill,
    ProcessingEvent,
    Resume,
    ResumeScore,
    Skill,
    SystemSetting,
)
from services.info_extractor import extract_candidate_profile
from services.scoring_engine import normalize_weights, score_resume
from services.text_extractor import OCRRequiredError, TextExtractionError, extract_text

logger = logging.getLogger("talentai.pipeline")

_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="talentai-worker")
_LOCK = threading.Lock()
_IN_FLIGHT: set[int] = set()


def record_event(resume_id: int, event_type: str, event_status: str = "success", details: str = "") -> ProcessingEvent:
    """Persist an immutable pipeline event record."""
    ev = ProcessingEvent(
        resume_id=resume_id,
        event_type=event_type,
        event_status=event_status,
        event_details=details,
    )
    db.session.add(ev)
    db.session.commit()
    return ev


def get_active_vocabulary() -> list[dict]:
    """Load active configurable skills from DB, falling back to defaults."""
    skills = Skill.query.filter_by(is_active=True).order_by(Skill.id.asc()).all()
    if skills:
        return [{"id": s.id, "skill_name": s.skill_name, "skill_category": s.skill_category} for s in skills]
    return list(DEFAULT_TECHNICAL_SKILLS)


def get_scoring_weights() -> dict:
    """Load configurable scoring weights from SystemSetting or return defaults."""
    setting = SystemSetting.query.filter_by(key="scoring_weights").first()
    if setting and isinstance(setting.value, dict):
        return normalize_weights(setting.value)
    return dict(DEFAULT_SCORING_WEIGHTS)


def process_resume_job(resume_id: int, simulate_step_delay: float = 0.0) -> bool:
    """Execute the full event-driven pipeline for a single resume ID."""
    with _LOCK:
        if resume_id in _IN_FLIGHT:
            logger.info("Skipping duplicate processing for resume_id=%s (already in flight)", resume_id)
            return False
        _IN_FLIGHT.add(resume_id)

    try:
        resume = db.session.get(Resume, resume_id)
        if not resume:
            logger.error("Resume %s not found for processing.", resume_id)
            return False

        if resume.processing_status == "completed":
            logger.info("Resume %s is already completed; skipping duplicate run.", resume_id)
            return True

        resume.processing_status = "processing"
        resume.error_message = None
        db.session.commit()

        # 1. File validation check
        if not os.path.exists(resume.file_path):
            raise TextExtractionError("Stored resume file could not be located on disk.")
        record_event(
            resume.id,
            "resume.validation.completed",
            "success",
            f"Validated {resume.file_type.upper()} file ({resume.file_size} bytes).",
        )
        if simulate_step_delay:
            time.sleep(simulate_step_delay)

        # 2. Text extraction & cleaning
        extraction = extract_text(resume.file_path, resume.file_type)
        resume.extracted_text = extraction.text
        db.session.commit()

        warn_note = f" Warnings: {'; '.join(extraction.warnings)}" if extraction.warnings else ""
        record_event(
            resume.id,
            "resume.text.extracted",
            "success",
            f"Extracted {len(extraction.text)} characters across {extraction.page_count} page(s).{warn_note}",
        )
        if simulate_step_delay:
            time.sleep(simulate_step_delay)

        # 3. Candidate profile & skill extraction
        vocab = get_active_vocabulary()
        profile = extract_candidate_profile(extraction.text, vocabulary=vocab)

        # Replace existing candidate record cleanly if retrying
        if resume.candidate:
            db.session.delete(resume.candidate)
            db.session.flush()

        candidate = Candidate(
            resume_id=resume.id,
            name=profile["name"],
            email=profile["email"],
            phone=profile["phone"],
            confidence_json=json.dumps(profile["confidence"]),
        )
        db.session.add(candidate)
        db.session.flush()

        record_event(
            resume.id,
            "candidate.profile.extracted",
            "success",
            f"Name={profile['name'] or 'Not detected'}, Email={'found' if profile['email'] else 'missing'}, Phone={'found' if profile['phone'] else 'missing'}.",
        )
        if simulate_step_delay:
            time.sleep(simulate_step_delay)

        # Persist unique skills
        skill_map = {s.skill_name.lower(): s for s in Skill.query.all()}
        detected_skills = profile["skills"]
        for item in detected_skills:
            skill_obj = skill_map.get(item["skill_name"].lower())
            if not skill_obj:
                skill_obj = Skill(
                    skill_name=item["skill_name"],
                    skill_category=item["skill_category"],
                    is_active=True,
                )
                db.session.add(skill_obj)
                db.session.flush()
                skill_map[skill_obj.skill_name.lower()] = skill_obj
            db.session.add(CandidateSkill(candidate_id=candidate.id, skill_id=skill_obj.id))

        db.session.commit()
        record_event(
            resume.id,
            "candidate.skills.identified",
            "success",
            f"Identified {len(detected_skills)} technical skill(s) from active vocabulary.",
        )
        if simulate_step_delay:
            time.sleep(simulate_step_delay)

        # 4. Transparent scoring engine
        weights = get_scoring_weights()
        score_data = score_resume(extraction.text, detected_skills=detected_skills, weights=weights)

        if resume.score:
            db.session.delete(resume.score)
            db.session.flush()

        score_obj = ResumeScore(
            resume_id=resume.id,
            impact_score=score_data["impact_score"],
            brevity_score=score_data["brevity_score"],
            style_score=score_data["style_score"],
            soft_skills_score=score_data["soft_skills_score"],
            overall_score=score_data["overall_score"],
            weights_json=json.dumps(score_data["weights"]),
            explanation_json=json.dumps(score_data["explanation"]),
        )
        db.session.add(score_obj)

        resume.processing_status = "completed"
        resume.processed_at = datetime.now(timezone.utc)
        db.session.commit()

        record_event(
            resume.id,
            "resume.scoring.completed",
            "success",
            f"Computed overall heuristic talent score: {score_data['overall_score']}/100.",
        )
        return True

    except OCRRequiredError as exc:
        db.session.rollback()
        resume = db.session.get(Resume, resume_id)
        if resume:
            resume.processing_status = "ocr_required"
            resume.error_message = str(exc)
            resume.processed_at = datetime.now(timezone.utc)
            db.session.commit()
            record_event(resume.id, "resume.processing.failed", "warning", str(exc))
        return False

    except TextExtractionError as exc:
        db.session.rollback()
        resume = db.session.get(Resume, resume_id)
        if resume:
            resume.processing_status = "failed"
            resume.error_message = str(exc)
            resume.processed_at = datetime.now(timezone.utc)
            db.session.commit()
            record_event(resume.id, "resume.processing.failed", "failed", str(exc))
        return False

    except Exception as exc:
        db.session.rollback()
        logger.exception("Unexpected error processing resume_id=%s", resume_id)
        resume = db.session.get(Resume, resume_id)
        if resume:
            resume.processing_status = "failed"
            resume.error_message = f"Internal processing error: {exc}"
            resume.processed_at = datetime.now(timezone.utc)
            db.session.commit()
            record_event(resume.id, "resume.processing.failed", "failed", f"Unexpected error: {exc}")
        return False

    finally:
        with _LOCK:
            _IN_FLIGHT.discard(resume_id)


def _run_in_app_context(app, resume_id: int, delay: float = 0.0):
    with app.app_context():
        process_resume_job(resume_id, simulate_step_delay=delay)


def dispatch_resume_processing(app, resume_id: int, emit_upload_event: bool = True) -> str:
    """Emit initial upload event and schedule pipeline according to PROCESSING_MODE."""
    if emit_upload_event:
        record_event(resume_id, "resume.uploaded", "success", "Resume stored securely and queued for pipeline.")

    mode = app.config.get("PROCESSING_MODE", "thread").lower()
    if mode == "sync":
        process_resume_job(resume_id, simulate_step_delay=0.0)
        return "sync"
    elif mode == "celery":
        try:
            from celery_worker import process_resume_celery_task
            process_resume_celery_task.delay(resume_id)
            return "celery"
        except Exception as exc:
            logger.warning("Celery dispatch failed (%s); falling back to thread executor.", exc)

    _EXECUTOR.submit(_run_in_app_context, app, resume_id, 0.15)
    return "thread"


def retry_resume_processing(app, resume_id: int) -> tuple[bool, str]:
    """Reset a failed/ocr_required/queued resume and re-dispatch processing."""
    with _LOCK:
        if resume_id in _IN_FLIGHT:
            return False, "Resume is currently being processed."

    resume = db.session.get(Resume, resume_id)
    if not resume:
        return False, "Resume not found."
    if resume.processing_status == "completed":
        return False, "Resume has already been processed successfully."

    resume.processing_status = "queued"
    resume.error_message = None
    db.session.commit()
    record_event(resume.id, "resume.uploaded", "success", "Manual retry requested; re-queued for processing.")
    dispatch_resume_processing(app, resume.id, emit_upload_event=False)
    return True, "Resume re-queued for processing."

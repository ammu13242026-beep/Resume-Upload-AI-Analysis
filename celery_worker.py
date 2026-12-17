"""Optional Celery + Redis background worker for production deployments."""

import os
from celery import Celery

celery_app = Celery(
    "talentai",
    broker=os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0"),
    backend=os.environ.get("CELERY_RESULT_BACKEND", "redis://localhost:6379/0"),
)


@celery_app.task(name="talentai.process_resume", bind=True, max_retries=3)
def process_resume_celery_task(self, resume_id: int):
    from app import create_app
    from services.event_pipeline import process_resume_job

    flask_app = create_app(os.environ.get("FLASK_ENV", "production"))
    with flask_app.app_context():
        try:
            return process_resume_job(resume_id)
        except Exception as exc:
            raise self.retry(exc=exc, countdown=5)

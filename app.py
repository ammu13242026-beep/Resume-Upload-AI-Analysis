"""Flask application factory and entry point for TalentAI."""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, render_template
from flask_login import current_user

load_dotenv()

from config import CONFIG_MAP
from extensions import csrf, db, login_manager


def create_app(config_name: str | None = None) -> Flask:
    app = Flask(__name__)

    env = config_name or os.environ.get("FLASK_ENV", "development")
    cfg_cls = CONFIG_MAP.get(env, CONFIG_MAP["development"])
    app.config.from_object(cfg_cls)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.INFO if not app.debug else logging.DEBUG,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from routes.admin_dashboard import admin_bp
    from routes.api import api_bp
    from routes.auth import auth_bp
    from routes.public import public_bp
    from routes.user_dashboard import user_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp)

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @app.context_processor
    def inject_notifications():
        if not current_user.is_authenticated:
            return {"nav_notifications": []}
        from models import ProcessingEvent, Resume

        if current_user.is_admin:
            events = ProcessingEvent.query.order_by(ProcessingEvent.id.desc()).limit(5).all()
        else:
            events = (
                ProcessingEvent.query.join(Resume, ProcessingEvent.resume_id == Resume.id)
                .filter(Resume.user_id == current_user.id)
                .order_by(ProcessingEvent.id.desc())
                .limit(5)
                .all()
            )
        return {"nav_notifications": events}

    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def page_not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def file_too_large(error):
        return render_template("errors/404.html", custom_title="File Too Large", custom_message="Uploaded file exceeds the 5 MB limit."), 413

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    with app.app_context():
        db.create_all()
        from seed import seed_core_vocabulary_and_settings, seed_demo_users_and_resumes

        seed_core_vocabulary_and_settings()
        if app.config.get("SEED_DEMO_DATA", False):
            seed_demo_users_and_resumes(app)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=app.config.get("DEBUG", True))

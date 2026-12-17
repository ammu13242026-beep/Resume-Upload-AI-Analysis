"""Authentication routes: registration, login, logout, and safe redirects."""

import logging
import re
from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from extensions import db
from models import User
from utils.security import mask_email_for_log, rate_limit

auth_bp = Blueprint("auth", __name__)
logger = logging.getLogger("talentai.auth")

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.\-]{3,40}$")


def _is_safe_next_url(target: str | None) -> bool:
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/")


@auth_bp.route("/login", methods=["GET", "POST"])
@rate_limit(max_requests=25, window_seconds=60, scope="login")
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin.overview" if current_user.is_admin else "user.overview"))

    if request.method == "POST":
        identifier = (request.form.get("identifier") or "").strip()
        password = request.form.get("password") or ""
        remember = bool(request.form.get("remember"))

        if not identifier or not password:
            flash("Please enter both your email/username and password.", "danger")
            return render_template("auth/login.html"), 400

        user = User.query.filter(
            (User.email == identifier.lower()) | (User.username == identifier)
        ).first()

        if not user or not user.check_password(password):
            logger.warning("Failed login attempt for identifier=%s", mask_email_for_log(identifier))
            flash("Invalid credentials. Please verify your email/username and password.", "danger")
            return render_template("auth/login.html"), 401

        if not user.is_active:
            flash("This account has been deactivated. Contact an HR administrator.", "danger")
            return render_template("auth/login.html"), 403

        login_user(user, remember=remember)
        logger.info("User signed in: user_id=%s role=%s", user.id, user.role)
        flash(f"Welcome back, {user.display_name}!", "success")

        next_url = request.args.get("next") or request.form.get("next")
        if _is_safe_next_url(next_url):
            return redirect(next_url)

        return redirect(url_for("admin.overview" if user.is_admin else "user.overview"))

    return render_template("auth/login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
@rate_limit(max_requests=15, window_seconds=60, scope="register")
def register():
    if current_user.is_authenticated:
        return redirect(url_for("admin.overview" if current_user.is_admin else "user.overview"))

    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        username = (request.form.get("username") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        errors = []
        if not username or not USERNAME_PATTERN.match(username):
            errors.append("Username must be 3–40 characters (letters, numbers, dot, underscore, or hyphen).")
        if not email or not EMAIL_PATTERN.match(email):
            errors.append("Please provide a valid email address.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")

        if User.query.filter_by(username=username).first():
            errors.append("That username is already taken.")
        if User.query.filter_by(email=email).first():
            errors.append("An account with this email already exists.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "auth/register.html",
                form_data={"full_name": full_name, "username": username, "email": email},
            ), 400

        # Public self-registration always creates a standard 'user' role (least privilege)
        user = User(
            username=username,
            email=email,
            full_name=full_name or username,
            role="user",
            is_active_account=True,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        logger.info("New user registered: user_id=%s email=%s", user.id, mask_email_for_log(email))
        login_user(user)
        flash("Account created successfully! Welcome to TalentAI.", "success")
        return redirect(url_for("user.overview"))

    return render_template("auth/register.html", form_data={})


@auth_bp.route("/logout", methods=["POST", "GET"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out securely.", "info")
    return redirect(url_for("public.home"))

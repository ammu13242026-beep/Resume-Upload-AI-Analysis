"""Security, validation, rate limiting, and authorization utilities."""

from collections import defaultdict
from functools import wraps
import hashlib
import logging
import os
import re
import time
import uuid
import zipfile
from flask import abort, current_app, flash, redirect, request, url_for
from flask_login import current_user
from werkzeug.utils import secure_filename

logger = logging.getLogger("talentai.security")

# Simple thread-safe-enough in-memory sliding window rate limiter for academic / single-node runs
_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)


def admin_required(fn):
    """Restrict access strictly to authenticated HR Admin users."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return current_app.login_manager.unauthorized()
        if not current_user.is_admin:
            logger.warning(
                "Unauthorized admin access attempt by user_id=%s path=%s",
                current_user.id,
                request.path,
            )
            abort(403)
        return fn(*args, **kwargs)
    return wrapper


def rate_limit(max_requests: int = 15, window_seconds: int = 60, scope: str = "default"):
    """Lightweight sliding-window rate limiter decorator."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_app.config.get("RATE_LIMIT_ENABLED", True):
                return fn(*args, **kwargs)
            ip = request.headers.get("X-Forwarded-For", request.remote_addr or "local").split(",")[0].strip()
            key = f"{scope}:{ip}"
            now = time.monotonic()
            bucket = _RATE_BUCKETS[key]
            _RATE_BUCKETS[key] = [t for t in bucket if now - t < window_seconds]
            if len(_RATE_BUCKETS[key]) >= max_requests:
                logger.warning("Rate limit exceeded for scope=%s", scope)
                if request.is_json or request.path.startswith("/api/"):
                    return {"error": "Too many requests. Please wait a moment and try again."}, 429
                flash("Too many attempts. Please wait a moment before trying again.", "danger")
                return redirect(request.referrer or url_for("public.home")), 429
            _RATE_BUCKETS[key].append(now)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def allowed_file_extension(filename: str) -> tuple[bool, str]:
    if not filename or "." not in filename:
        return False, ""
    ext = filename.rsplit(".", 1)[1].lower().strip()
    allowed = current_app.config.get("ALLOWED_EXTENSIONS", {"pdf", "docx", "txt"})
    return ext in allowed, ext


def validate_uploaded_file(file_storage) -> tuple[bool, str, dict]:
    """Validate extension, filename, size, and file signature/structure."""
    if not file_storage or not file_storage.filename:
        return False, "No file was selected for upload.", {}

    original_name = secure_filename(file_storage.filename)
    if not original_name:
        return False, "Invalid filename.", {}

    is_allowed, ext = allowed_file_extension(original_name)
    if not is_allowed:
        return False, "Unsupported file format. Please upload a PDF, DOCX, or TXT resume.", {}

    stream = file_storage.stream
    stream.seek(0, os.SEEK_END)
    size = stream.tell()
    stream.seek(0)

    max_size = current_app.config.get("MAX_CONTENT_LENGTH", 5 * 1024 * 1024)
    if size <= 0:
        return False, "The uploaded file is empty.", {}
    if size > max_size:
        max_mb = round(max_size / (1024 * 1024), 1)
        return False, f"File exceeds the maximum allowed size of {max_mb} MB.", {}

    header = stream.read(4096)
    stream.seek(0)

    if ext == "pdf":
        if not header.lstrip().startswith(b"%PDF"):
            return False, "File extension is .pdf, but the file header is not a valid PDF document.", {}
    elif ext == "docx":
        if not header.startswith(b"PK"):
            return False, "File extension is .docx, but the file is not a valid DOCX archive.", {}
        try:
            with zipfile.ZipFile(stream) as zf:
                names = set(zf.namelist())
                if "word/document.xml" not in names:
                    stream.seek(0)
                    return False, "Invalid DOCX document structure (missing word/document.xml).", {}
        except zipfile.BadZipFile:
            stream.seek(0)
            return False, "Corrupted DOCX file.", {}
        stream.seek(0)
    elif ext == "txt":
        if b"\x00" in header:
            return False, "TXT resume appears to contain binary data rather than plain text.", {}

    # Compute SHA-256 hash for duplicate tracking & auditability
    hasher = hashlib.sha256()
    while True:
        chunk = stream.read(8192)
        if not chunk:
            break
        hasher.update(chunk)
    stream.seek(0)

    stored_name = f"{uuid.uuid4().hex}.{ext}"
    return True, "", {
        "original_filename": original_name,
        "stored_filename": stored_name,
        "file_type": ext,
        "file_size": size,
        "file_hash": hasher.hexdigest(),
    }


def mask_email_for_log(email: str | None) -> str:
    """Privacy-aware masking for application logs."""
    if not email or "@" not in email:
        return "[redacted]"
    local, domain = email.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@{domain}"


def sanitize_filename_for_header(filename: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", filename or "resume")

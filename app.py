import logging
import os
import secrets
import sqlite3
from pathlib import Path
from uuid import uuid4

from flask import Flask, flash, redirect, render_template, request, session, url_for
from PIL import Image, UnidentifiedImageError
from werkzeug.exceptions import HTTPException
from werkzeug.utils import secure_filename

from models.model import extract_text
from utils.duplicate import check_duplicate, get_hash

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))
DATABASE_PATH = os.getenv("DATABASE_PATH", str(BASE_DIR / "database.db"))
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "tif", "tiff"}
MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", str(5 * 1024 * 1024)))

app = Flask(__name__)
app.config.update(
    UPLOAD_FOLDER=UPLOAD_FOLDER,
    MAX_CONTENT_LENGTH=MAX_CONTENT_LENGTH,
    SECRET_KEY=os.getenv("SECRET_KEY", secrets.token_hex(32)),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("digmap")


def init_db() -> None:
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            filehash TEXT NOT NULL UNIQUE,
            extracted_text TEXT,
            status TEXT DEFAULT 'Pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_records_filehash ON records(filehash)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_records_status ON records(status)")
    conn.commit()
    conn.close()


def is_authenticated() -> bool:
    return session.get("user") == "admin"


def verify_admin_credentials(username: str, password: str) -> bool:
    expected_username = (os.getenv("ADMIN_USERNAME") or "admin").strip()
    expected_password = (os.getenv("ADMIN_PASSWORD") or "admin123").strip()
    return username == expected_username and password == expected_password


def generate_csrf_token() -> str:
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


def verify_csrf_token() -> bool:
    expected = session.get("csrf_token")
    provided = request.form.get("csrf_token", "")
    return bool(expected and provided and secrets.compare_digest(expected, provided))


def get_uploaded_image_info() -> dict | None:
    file_path = session.get("file_path")
    if not file_path:
        return None

    path = Path(file_path)
    if not path.is_file():
        clear_uploaded_image()
        return None

    return {"path": str(path), "filename": path.name}


def store_uploaded_image(file_path: Path, filename: str) -> None:
    session["file_path"] = str(file_path)
    session["filename"] = filename


def clear_uploaded_image() -> None:
    session.pop("file_path", None)
    session.pop("filename", None)


def require_uploaded_image() -> dict | None:
    uploaded_image = get_uploaded_image_info()
    if uploaded_image is None:
        flash("No uploaded image is available. Please upload an image to continue.", "error")
        return None
    return uploaded_image


def validate_upload_file(file_storage) -> tuple[Path, str]:
    if not file_storage or not file_storage.filename:
        raise ValueError("No image uploaded. Please choose a file first.")

    filename = secure_filename(file_storage.filename)
    if not filename or "." not in filename:
        raise ValueError("Invalid image filename.")

    extension = filename.rsplit(".", 1)[1].lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Invalid image format. Please upload a JPG, PNG, GIF, WebP, or TIFF image.")

    if file_storage.content_length and file_storage.content_length > app.config["MAX_CONTENT_LENGTH"]:
        raise ValueError("File size exceeds the 5 MB limit.")

    try:
        file_storage.stream.seek(0)
        with Image.open(file_storage.stream) as img:
            img.verify()
        file_storage.stream.seek(0)
        with Image.open(file_storage.stream) as img:
            img.load()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("Unable to process the image. Please upload a valid image file.") from exc

    safe_name = f"{uuid4().hex}{Path(filename).suffix.lower()}"
    target_path = Path(app.config["UPLOAD_FOLDER"]) / safe_name
    file_storage.save(str(target_path))

    return target_path, filename


def get_db_connection() -> sqlite3.Connection:
    try:
        conn = sqlite3.connect(DATABASE_PATH)
    except sqlite3.Error as exc:
        raise RuntimeError("Database connection failed. Please try again later.") from exc
    conn.row_factory = sqlite3.Row
    return conn


@app.before_request
def enforce_csrf():
    if request.method == "POST" and request.path in {"/upload", "/approve", "/reject", "/docs", "/clear-upload"}:
        if not verify_csrf_token():
            logger.warning("CSRF validation failed for %s", request.path)
            return "Invalid CSRF token", 400


@app.context_processor
def inject_csrf_token():
    return {"csrf_token": generate_csrf_token()}


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline';"
    return response


init_db()


@app.errorhandler(413)
def handle_too_large(_error):
    return render_template("error.html", title="File too large", message="The uploaded file exceeds the allowed size limit."), 413


@app.errorhandler(404)
def handle_not_found(_error):
    return render_template("error.html", title="Page not found", message="The requested page could not be found."), 404


@app.errorhandler(Exception)
def handle_unexpected_error(error):
    if isinstance(error, HTTPException):
        return render_template("error.html", title="Request error", message=error.description), error.code

    logger.exception("Unhandled exception", exc_info=error)
    return render_template("error.html", title="Unexpected server error", message="Something went wrong. Please try again later."), 500


@app.route("/")
def login_page():
    return render_template("login.html")


@app.route("/health")
def health_check():
    return {"status": "ok"}, 200


@app.route("/login", methods=["POST"])
def login():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    if verify_admin_credentials(username, password):
        session.clear()
        session["user"] = "admin"
        flash("Welcome back. You are now signed in.", "success")
        return redirect(url_for("index"))

    logger.warning("Failed login attempt for user=%s", username)
    flash("Invalid username or password.", "error")
    return redirect(url_for("login_page"))


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("login_page"))


@app.route("/index")
def index():
    if not is_authenticated():
        return redirect(url_for("login_page"))

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) AS total FROM records")
        total = cursor.fetchone()["total"]
        conn.close()
    except RuntimeError as exc:
        logger.exception("Database query failed")
        flash(str(exc), "error")
        total = 0

    accuracy = 97 if total > 0 else 0
    avg_time = 2 if total > 0 else 0
    uploaded_image = get_uploaded_image_info()

    return render_template("index.html", total=total, accuracy=accuracy, avg_time=avg_time, uploaded_image=uploaded_image)


@app.route("/upload", methods=["POST"])
def upload_file():
    if not is_authenticated():
        return redirect(url_for("login_page"))

    try:
        file = request.files.get("file")
        upload_path, filename = validate_upload_file(file)
    except ValueError as exc:
        logger.warning("Upload rejected: %s", str(exc))
        flash(str(exc), "error")
        return redirect(url_for("index"))
    except RuntimeError as exc:
        logger.exception("Upload storage failed")
        flash(str(exc), "error")
        return redirect(url_for("index"))

    filehash = get_hash(str(upload_path))

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM records WHERE filehash = ?", (filehash,))
        duplicate_exists = cursor.fetchone() is not None
        conn.close()
    except RuntimeError as exc:
        upload_path.unlink(missing_ok=True)
        flash(str(exc), "error")
        return redirect(url_for("index"))

    if duplicate_exists:
        upload_path.unlink(missing_ok=True)
        flash("Duplicate artifact detected. This image already exists in the database.", "error")
        return redirect(url_for("index"))

    store_uploaded_image(upload_path, filename)
    flash("Image uploaded successfully. You can continue through the workflow.", "success")
    return redirect(url_for("verify_page"))


@app.route("/dashboard")
def dashboard():
    if not is_authenticated():
        return redirect(url_for("login_page"))

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) AS total FROM records")
        total = cursor.fetchone()["total"]
        cursor.execute("SELECT COUNT(*) AS approved FROM records WHERE status='Approved'")
        approved = cursor.fetchone()["approved"]
        cursor.execute("SELECT COUNT(*) AS rejected FROM records WHERE status='Rejected'")
        rejected = cursor.fetchone()["rejected"]
        cursor.execute("SELECT COUNT(*) AS pending FROM records WHERE status='Pending'")
        pending = cursor.fetchone()["pending"]
        cursor.execute("SELECT id, filename, status, created_at FROM records ORDER BY id DESC")
        rows = cursor.fetchall()
        conn.close()
    except RuntimeError as exc:
        logger.exception("Dashboard query failed")
        flash(str(exc), "error")
        total = approved = rejected = pending = 0
        rows = []

    return render_template(
        "dashboard.html",
        total=total,
        verified=approved,
        rejected=rejected,
        pending=pending,
        rows=rows,
    )


@app.route("/go-dashboard")
def go_dashboard():
    return redirect(url_for("dashboard"))


@app.route("/go-index")
def go_index():
    return redirect(url_for("index"))


@app.route("/duplicate")
def duplicate_page():
    uploaded_image = require_uploaded_image()
    if uploaded_image is None:
        return redirect(url_for("index"))

    is_duplicate = check_duplicate(uploaded_image["path"])
    result = "⚠️ Duplicate File" if is_duplicate else "✅ Unique File"
    return render_template("duplicate.html", result=result, uploaded_image=uploaded_image)


@app.route("/feature")
def feature_page():
    uploaded_image = require_uploaded_image()
    if uploaded_image is None:
        return redirect(url_for("index"))

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, filename, status, created_at FROM records ORDER BY id DESC")
        rows = cursor.fetchall()
        conn.close()
    except RuntimeError as exc:
        logger.exception("Feature query failed")
        flash(str(exc), "error")
        rows = []

    return render_template("feature.html", rows=rows, uploaded_image=uploaded_image)


@app.route("/verify")
def verify_page():
    uploaded_image = require_uploaded_image()
    if uploaded_image is None:
        return redirect(url_for("index"))

    filehash = get_hash(uploaded_image["path"])

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM records WHERE filehash = ?", (filehash,))
        data = cursor.fetchone()
        conn.close()
    except RuntimeError as exc:
        logger.exception("Verify query failed")
        flash(str(exc), "error")
        data = None

    message = "✅ Image already exists in the database." if data else "🆕 New image ready for verification."
    return render_template("verify.html", message=message, filename=uploaded_image["filename"], uploaded_image=uploaded_image)


@app.route("/docs", methods=["GET", "POST"])
def docs_page():
    if not is_authenticated():
        return redirect(url_for("login_page"))

    uploaded_image = require_uploaded_image()
    if uploaded_image is None:
        return redirect(url_for("index"))

    if request.method == "POST":
        try:
            text = extract_text(uploaded_image["path"])
            filehash = get_hash(uploaded_image["path"])
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM records WHERE filehash = ?", (filehash,))
            existing = cursor.fetchone()
            if existing is None:
                cursor.execute(
                    "INSERT INTO records (filename, filehash, extracted_text, status) VALUES (?, ?, ?, ?)",
                    (uploaded_image["filename"], filehash, text, "Pending"),
                )
                conn.commit()
                conn.close()
                clear_uploaded_image()
                flash("Documentation saved successfully.", "success")
                return redirect(url_for("index"))

            conn.close()
            flash("This image already exists in the database.", "error")
            return render_template("docs.html", message="This image already exists in the database.", filename=uploaded_image["filename"], text=text, uploaded_image=uploaded_image)
        except RuntimeError as exc:
            logger.exception("Documentation save failed")
            flash(str(exc), "error")
            return render_template("docs.html", message="Unable to save documentation right now.", filename=uploaded_image["filename"], text=extract_text(uploaded_image["path"]), uploaded_image=uploaded_image)

    text = extract_text(uploaded_image["path"])
    return render_template("docs.html", message="Ready to save this artifact to the database.", filename=uploaded_image["filename"], text=text, uploaded_image=uploaded_image)


@app.route("/human")
def human_page():
    if not is_authenticated():
        return redirect(url_for("login_page"))

    uploaded_image = require_uploaded_image()
    if uploaded_image is None:
        return redirect(url_for("index"))

    text = extract_text(uploaded_image["path"])
    return render_template("human.html", text=text, uploaded_image=uploaded_image)


@app.route("/approve", methods=["POST"])
def approve():
    if not is_authenticated():
        return redirect(url_for("login_page"))

    uploaded_image = require_uploaded_image()
    if uploaded_image is None:
        return redirect(url_for("index"))

    filehash = get_hash(uploaded_image["path"])

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM records WHERE filehash = ?", (filehash,))
        exists = cursor.fetchone()
        if exists is None:
            cursor.execute(
                "INSERT INTO records (filename, filehash, extracted_text, status) VALUES (?, ?, ?, ?)",
                (uploaded_image["filename"], filehash, extract_text(uploaded_image["path"]), "Approved"),
            )
        else:
            cursor.execute("UPDATE records SET status='Approved' WHERE filehash=?", (filehash,))
        conn.commit()
        conn.close()
    except RuntimeError as exc:
        logger.exception("Approval update failed")
        flash(str(exc), "error")
        return redirect(url_for("human_page"))

    flash("Human verification completed. The artifact has been marked as approved.", "success")
    return redirect(url_for("human_page"))


@app.route("/reject", methods=["POST"])
def reject():
    if not is_authenticated():
        return redirect(url_for("login_page"))

    uploaded_image = require_uploaded_image()
    if uploaded_image is None:
        return redirect(url_for("index"))

    filehash = get_hash(uploaded_image["path"])

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM records WHERE filehash = ?", (filehash,))
        exists = cursor.fetchone()
        if exists is None:
            cursor.execute(
                "INSERT INTO records (filename, filehash, extracted_text, status) VALUES (?, ?, ?, ?)",
                (uploaded_image["filename"], filehash, extract_text(uploaded_image["path"]), "Rejected"),
            )
        else:
            cursor.execute("UPDATE records SET status='Rejected' WHERE filehash=?", (filehash,))
        conn.commit()
        conn.close()
    except RuntimeError as exc:
        logger.exception("Rejection update failed")
        flash(str(exc), "error")
        return redirect(url_for("human_page"))

    flash("Human verification completed. The artifact has been marked as rejected.", "success")
    return redirect(url_for("human_page"))


@app.route("/clear-upload", methods=["POST"])
def clear_upload():
    if not is_authenticated():
        return redirect(url_for("login_page"))

    clear_uploaded_image()
    flash("The uploaded image has been cleared from the session.", "info")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False)
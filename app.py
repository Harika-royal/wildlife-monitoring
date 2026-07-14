"""
AI Wildlife Monitoring System
==============================
A Flask web application that uses YOLOv8 to detect animals in uploaded images.
Stores detection results in SQLite and provides a dashboard with statistics.

Author: Wildlife Monitor
Version: 1.0.0
"""

import os
import uuid
import sqlite3
import json
import cv2
import numpy as np
from datetime import datetime
from pathlib import Path
from functools import wraps

from dotenv import load_dotenv
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, jsonify, send_from_directory, abort
)
from werkzeug.utils import secure_filename
from PIL import Image

# Load variables from a local .env file if present (no-op if it doesn't exist).
# In hosted environments (Replit, Render, Railway, etc.) real env vars/secrets
# already take precedence and this is simply a harmless no-op.
load_dotenv()

# ---------------------------------------------------------------------------
# App Initialisation
# ---------------------------------------------------------------------------

app = Flask(__name__)

# Secret key for session management.
# Reads SESSION_SECRET from the environment (.env locally, or your host's
# secret manager in production — e.g. Replit Secrets, Render/Railway env vars).
# Falls back to a random key so the app still starts in dev, but sessions are
# invalidated on each restart when the fallback is used.
_secret = os.environ.get("SESSION_SECRET") or os.environ.get("SECRET_KEY")
if not _secret:
    import secrets as _secrets
    _secret = _secrets.token_hex(32)
app.secret_key = _secret

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_DIR        = Path(__file__).parent
UPLOAD_FOLDER   = BASE_DIR / "uploads"
DATABASE_FOLDER = BASE_DIR / "database"
MODEL_FOLDER    = BASE_DIR / "model"
DB_PATH         = DATABASE_FOLDER / "wildlife.db"

ALLOWED_EXTENSIONS  = {"png", "jpg", "jpeg", "gif", "bmp", "webp"}
MAX_CONTENT_LENGTH  = 16 * 1024 * 1024          # 16 MB upload limit

app.config["UPLOAD_FOLDER"]      = str(UPLOAD_FOLDER)
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

# Ensure all required directories exist
for folder in [UPLOAD_FOLDER, DATABASE_FOLDER, MODEL_FOLDER]:
    folder.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# COCO animal class IDs (from YOLOv8 / COCO-80 dataset)
# ---------------------------------------------------------------------------
ANIMAL_CLASS_IDS = {
    14: "Bird",
    15: "Cat",
    16: "Dog",
    17: "Horse",
    18: "Sheep",
    19: "Cow",
    20: "Elephant",
    21: "Bear",
    22: "Zebra",
    23: "Giraffe",
}

# Bounding-box colours per species (BGR for OpenCV)
BBOX_COLORS = {
    "Bird":     (0,   200, 255),
    "Cat":      (255,  50,  50),
    "Dog":      ( 50, 255,  50),
    "Horse":    (255, 165,   0),
    "Sheep":    (200,   0, 200),
    "Cow":      ( 30, 144, 255),
    "Elephant": (128, 128,   0),
    "Bear":     ( 64,   0, 128),
    "Zebra":    (  0, 128, 128),
    "Giraffe":  (255, 215,   0),
}
DEFAULT_COLOR = (0, 255, 200)

# ---------------------------------------------------------------------------
# Lazy-loaded YOLO model
# ---------------------------------------------------------------------------
_model = None

def get_model():
    """Load the YOLOv8 model once and cache it."""
    global _model
    if _model is None:
        from ultralytics import YOLO  # imported lazily to speed up startup
        model_path = MODEL_FOLDER / "yolov8n.pt"
        # ultralytics auto-downloads yolov8n.pt if not present
        _model = YOLO(str(model_path) if model_path.exists() else "yolov8n.pt")
    return _model


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

def get_db():
    """Open a new database connection."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row        # enables dict-like row access
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    """Create tables if they don't already exist."""
    with get_db() as conn:
        conn.executescript("""
            -- One row per uploaded image
            CREATE TABLE IF NOT EXISTS uploads (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                upload_id        TEXT    NOT NULL UNIQUE,
                original_file    TEXT    NOT NULL,
                processed_file   TEXT,
                total_animals    INTEGER DEFAULT 0,
                upload_datetime  TEXT    NOT NULL,
                status           TEXT    DEFAULT 'processed'
            );

            -- One row per detected animal in an image
            CREATE TABLE IF NOT EXISTS detections (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                upload_id    TEXT    NOT NULL,
                animal_name  TEXT    NOT NULL,
                confidence   REAL    NOT NULL,
                bbox_x1      REAL,
                bbox_y1      REAL,
                bbox_x2      REAL,
                bbox_y2      REAL,
                FOREIGN KEY (upload_id) REFERENCES uploads(upload_id)
            );
        """)


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------

def allowed_file(filename: str) -> bool:
    """Return True if the file extension is allowed."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def login_required(f):
    """Decorator that redirects to /login if the user is not authenticated."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user" not in session:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


# ---------------------------------------------------------------------------
# Detection logic
# ---------------------------------------------------------------------------

def run_detection(image_path: Path) -> dict:
    """
    Run YOLOv8 on *image_path* and return a dict with:
      - detections   : list of {animal_name, confidence, bbox}
      - processed_path: Path to the annotated output image
    """
    model = get_model()

    # Read the image with OpenCV
    img_bgr = cv2.imread(str(image_path))
    if img_bgr is None:
        # Fallback: convert with Pillow then re-read
        pil_img = Image.open(str(image_path)).convert("RGB")
        img_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

    # Run inference
    results = model(img_bgr, verbose=False)[0]

    detections = []
    annotated   = img_bgr.copy()
    h, w = annotated.shape[:2]
    font_scale = max(0.5, min(w, h) / 800)

    for box in results.boxes:
        cls_id     = int(box.cls[0])
        confidence = float(box.conf[0])

        # Only keep animal classes with confidence ≥ 30 %
        if cls_id not in ANIMAL_CLASS_IDS or confidence < 0.30:
            continue

        animal_name = ANIMAL_CLASS_IDS[cls_id]
        x1, y1, x2, y2 = [int(v) for v in box.xyxy[0]]
        color = BBOX_COLORS.get(animal_name, DEFAULT_COLOR)

        # Draw bounding box
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

        # Draw label background
        label = f"{animal_name}: {confidence:.0%}"
        (lw, lh), baseline = cv2.getTextSize(
            label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 2
        )
        label_y = max(y1 - 5, lh + 5)
        cv2.rectangle(
            annotated,
            (x1, label_y - lh - baseline),
            (x1 + lw, label_y + baseline),
            color, cv2.FILLED,
        )
        # White text on coloured background
        cv2.putText(
            annotated, label, (x1, label_y),
            cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 255), 2,
        )

        detections.append({
            "animal_name": animal_name,
            "confidence":  round(confidence, 4),
            "bbox":        {"x1": x1, "y1": y1, "x2": x2, "y2": y2},
        })

    # Save annotated image in the uploads folder
    stem   = image_path.stem
    suffix = image_path.suffix
    processed_name = f"detected_{stem}{suffix}"
    processed_path = image_path.parent / processed_name
    cv2.imwrite(str(processed_path), annotated)

    return {
        "detections":      detections,
        "processed_path":  processed_path,
        "processed_name":  processed_name,
    }


# ---------------------------------------------------------------------------
# Routes — authentication
# ---------------------------------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    """Simple username/password login (demo credentials hardcoded)."""
    if "user" in session:
        return redirect(url_for("home"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        # Demo credentials – replace with a real user table in production
        DEMO_USERS = {
            "admin":    "wildlife2024",
            "observer": "nature123",
        }

        if username in DEMO_USERS and DEMO_USERS[username] == password:
            session["user"] = username
            flash(f"Welcome back, {username}!", "success")
            return redirect(url_for("home"))
        else:
            flash("Invalid username or password.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    """Clear the session and redirect to login."""
    user = session.pop("user", None)
    if user:
        flash(f"Goodbye, {user}! You have been logged out.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Routes — pages
# ---------------------------------------------------------------------------

@app.route("/")
@login_required
def home():
    """Landing / home page with project overview."""
    with get_db() as conn:
        total_uploads  = conn.execute("SELECT COUNT(*) FROM uploads").fetchone()[0]
        total_detected = conn.execute("SELECT COUNT(*) FROM detections").fetchone()[0]
    return render_template("index.html",
                           total_uploads=total_uploads,
                           total_detected=total_detected)


@app.route("/dashboard")
@login_required
def dashboard():
    """Dashboard showing statistics and charts."""
    with get_db() as conn:
        total_uploads  = conn.execute("SELECT COUNT(*) FROM uploads").fetchone()[0]
        total_detected = conn.execute("SELECT COUNT(*) FROM detections").fetchone()[0]
        avg_confidence = conn.execute(
            "SELECT ROUND(AVG(confidence)*100, 1) FROM detections"
        ).fetchone()[0] or 0

        # Top species
        top_species = conn.execute("""
            SELECT animal_name, COUNT(*) as count
            FROM detections
            GROUP BY animal_name
            ORDER BY count DESC
            LIMIT 6
        """).fetchall()

        # Species distribution (for pie chart)
        species_dist = conn.execute("""
            SELECT animal_name, COUNT(*) as count
            FROM detections
            GROUP BY animal_name
            ORDER BY count DESC
        """).fetchall()

        # Daily detections (last 14 days)
        daily_data = conn.execute("""
            SELECT DATE(upload_datetime) as day, COUNT(*) as count
            FROM detections d
            JOIN uploads u ON d.upload_id = u.upload_id
            WHERE upload_datetime >= DATE('now', '-14 days')
            GROUP BY day
            ORDER BY day
        """).fetchall()

        # Recent uploads
        recent = conn.execute("""
            SELECT u.upload_id, u.original_file, u.processed_file,
                   u.total_animals, u.upload_datetime,
                   GROUP_CONCAT(d.animal_name, ', ') as animals
            FROM uploads u
            LEFT JOIN detections d ON u.upload_id = d.upload_id
            GROUP BY u.id
            ORDER BY u.id DESC
            LIMIT 8
        """).fetchall()

    return render_template(
        "dashboard.html",
        total_uploads=total_uploads,
        total_detected=total_detected,
        avg_confidence=avg_confidence,
        top_species=[dict(r) for r in top_species],
        species_dist=[dict(r) for r in species_dist],
        daily_data=[dict(r) for r in daily_data],
        recent=recent,
    )


@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    """Image upload page with real-time detection results."""
    if request.method == "GET":
        return render_template("upload.html")

    # ── POST: process the uploaded image ──────────────────────────────────
    if "image" not in request.files:
        flash("No file part in the request.", "danger")
        return redirect(request.url)

    file = request.files["image"]
    if file.filename == "":
        flash("No file selected.", "danger")
        return redirect(request.url)

    if not allowed_file(file.filename):
        flash("Unsupported file type. Use PNG, JPG, JPEG, GIF, BMP, or WEBP.", "danger")
        return redirect(request.url)

    # Save original image with a unique prefix
    original_name = secure_filename(file.filename)
    upload_id     = str(uuid.uuid4())[:8]
    unique_name   = f"{upload_id}_{original_name}"
    save_path     = UPLOAD_FOLDER / unique_name
    file.save(str(save_path))

    # Run detection
    try:
        result = run_detection(save_path)
    except Exception as exc:
        # Log the full error server-side; show a generic message to the user
        app.logger.exception("Detection failed for %s", unique_name)
        flash("Detection failed. Please try a different image.", "danger")
        return redirect(url_for("upload"))

    detections     = result["detections"]
    processed_name = result["processed_name"]

    # Persist to database
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        conn.execute(
            """INSERT INTO uploads
               (upload_id, original_file, processed_file, total_animals, upload_datetime)
               VALUES (?, ?, ?, ?, ?)""",
            (upload_id, unique_name, processed_name, len(detections), now),
        )
        for det in detections:
            bbox = det["bbox"]
            conn.execute(
                """INSERT INTO detections
                   (upload_id, animal_name, confidence, bbox_x1, bbox_y1, bbox_x2, bbox_y2)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (upload_id, det["animal_name"], det["confidence"],
                 bbox["x1"], bbox["y1"], bbox["x2"], bbox["y2"]),
            )

    return render_template(
        "upload.html",
        result=True,
        upload_id=upload_id,
        original_file=unique_name,
        processed_file=processed_name,
        detections=detections,
        total=len(detections),
        upload_time=now,
    )


@app.route("/history")
@login_required
def history():
    """Detection history with search and filter capabilities."""
    search  = request.args.get("search", "").strip()
    species = request.args.get("species", "").strip()
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (ValueError, TypeError):
        page = 1
    per_page = 20

    with get_db() as conn:
        # Build query
        conditions = []
        params: list = []

        if search:
            conditions.append("(d.animal_name LIKE ? OR u.original_file LIKE ?)")
            params += [f"%{search}%", f"%{search}%"]
        if species:
            conditions.append("d.animal_name = ?")
            params.append(species)

        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        base_query = f"""
            SELECT d.id, u.upload_id, d.animal_name, d.confidence,
                   u.original_file, u.processed_file, u.upload_datetime,
                   d.bbox_x1, d.bbox_y1, d.bbox_x2, d.bbox_y2
            FROM detections d
            JOIN uploads u ON d.upload_id = u.upload_id
            {where_clause}
            ORDER BY d.id DESC
        """

        total_rows = conn.execute(
            f"SELECT COUNT(*) FROM detections d JOIN uploads u ON d.upload_id = u.upload_id {where_clause}",
            params,
        ).fetchone()[0]

        rows = conn.execute(
            base_query + f" LIMIT {per_page} OFFSET {(page-1)*per_page}",
            params,
        ).fetchall()

        # All species for filter dropdown
        all_species = conn.execute(
            "SELECT DISTINCT animal_name FROM detections ORDER BY animal_name"
        ).fetchall()

    total_pages = max(1, (total_rows + per_page - 1) // per_page)

    return render_template(
        "history.html",
        rows=rows,
        search=search,
        species=species,
        all_species=[r[0] for r in all_species],
        page=page,
        total_pages=total_pages,
        total_rows=total_rows,
    )


@app.route("/about")
@login_required
def about():
    """About page with project information."""
    return render_template("about.html")


# ---------------------------------------------------------------------------
# Routes — file serving & API
# ---------------------------------------------------------------------------

@app.route("/uploads/<path:filename>")
@login_required
def serve_upload(filename):
    """Serve files from the uploads directory."""
    return send_from_directory(str(UPLOAD_FOLDER), filename)


@app.route("/api/stats")
@login_required
def api_stats():
    """JSON endpoint returning dashboard statistics."""
    with get_db() as conn:
        total_uploads  = conn.execute("SELECT COUNT(*) FROM uploads").fetchone()[0]
        total_detected = conn.execute("SELECT COUNT(*) FROM detections").fetchone()[0]
        top            = conn.execute(
            "SELECT animal_name FROM detections GROUP BY animal_name ORDER BY COUNT(*) DESC LIMIT 1"
        ).fetchone()
    return jsonify({
        "total_uploads":  total_uploads,
        "total_detected": total_detected,
        "top_species":    top[0] if top else "None",
    })


@app.route("/api/delete/<upload_id>", methods=["POST"])
@login_required
def delete_upload(upload_id):
    """Delete an upload and all its detections."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT original_file, processed_file FROM uploads WHERE upload_id = ?",
            (upload_id,),
        ).fetchone()
        if not row:
            return jsonify({"success": False, "message": "Upload not found"}), 404

        # Remove files from disk
        for fname in [row["original_file"], row["processed_file"]]:
            if fname:
                fpath = UPLOAD_FOLDER / fname
                if fpath.exists():
                    fpath.unlink()

        conn.execute("DELETE FROM detections WHERE upload_id = ?", (upload_id,))
        conn.execute("DELETE FROM uploads WHERE upload_id = ?",    (upload_id,))

    return jsonify({"success": True, "message": "Deleted successfully"})


# ---------------------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------------------

@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="Page not found."), 404


@app.errorhandler(413)
def too_large(e):
    flash("File is too large. Maximum size is 16 MB.", "danger")
    return redirect(url_for("upload"))


@app.errorhandler(500)
def server_error(e):
    return render_template("error.html", code=500, message="Internal server error."), 500


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)

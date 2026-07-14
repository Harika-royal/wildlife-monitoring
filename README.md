# 🦁 WildVision AI — Wildlife Monitoring System

An AI-powered wildlife detection web application built with **Flask**, **YOLOv8**, **OpenCV**, and **SQLite**.
Upload a wildlife photo and the system instantly detects animals, draws bounding boxes, and records the result.

---

## ✨ Features

- 🤖 **YOLOv8 detection** — real-time multi-animal detection per image
- 🎯 **10 species supported** — Bird, Cat, Dog, Horse, Sheep, Cow, Elephant, Bear, Zebra, Giraffe
- 📊 **Dashboard** — KPI cards, line chart, pie chart, top species ranking
- 🕐 **History** — searchable, filterable detection log with pagination
- ⬇️ **Download** — save annotated images with bounding boxes
- 📱 **Responsive** — works on desktop and mobile
- 🔐 **Session auth** — simple login/logout with demo credentials

---

## 🚀 Quick Start

### 1. Install Python 3.11
```bash
python --version   # should be 3.11.x (see runtime.txt)
```

### 2. Clone or extract the project
```bash
cd wildlife_monitor
```

### 3. Create a virtual environment (recommended)
```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
```

### 4. Install dependencies
```bash
pip install -r requirements.txt
```
> ⚠️ Must use `opencv-python-headless==4.10.0.84` exactly — the 5.x release is
> missing its compiled binary on several platforms. This is already pinned in
> `requirements.txt`; don't upgrade it separately.
>
> YOLOv8 (~6 MB model) is auto-downloaded from Ultralytics on the first detection.

### 5. Configure environment variables
```bash
cp .env.example .env
```
Then edit `.env` and set a real `SESSION_SECRET`:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```
Paste the output into `.env`.

### 6. Run the app (development)
```bash
python app.py
```
Open your browser at **http://localhost:5000**

### 7. Run the app (production, locally)
```bash
gunicorn app:app --bind 0.0.0.0:5000 --workers 2 --timeout 120
```

---

## 🔑 Demo Credentials

| Username   | Password      |
|------------|---------------|
| `admin`    | wildlife2024  |
| `observer` | nature123     |

---

## 📁 Project Structure

```
wildlife_monitor/
├── app.py                  # Flask application (routes, detection, DB)
├── requirements.txt        # Python dependencies (pinned)
├── runtime.txt             # Python version pin (Render/Heroku-style buildpacks)
├── Procfile                # Process definition for Render/Railway/Heroku
├── Dockerfile              # Container build for Render/Railway/Fly/self-hosted
├── .dockerignore
├── render.yaml             # Render Blueprint (one-click deploy config)
├── railway.json            # Railway deploy config
├── .env.example            # Environment variable template — copy to .env
├── .gitignore
├── README.md               # This file
│
├── templates/              # Jinja2 HTML templates
│   ├── base.html           # Shared layout with sidebar & topbar
│   ├── login.html          # Login page (standalone)
│   ├── index.html          # Home / landing page
│   ├── dashboard.html      # Dashboard with charts
│   ├── upload.html         # Image upload & detection results
│   ├── history.html        # Detection history table
│   ├── about.html          # About page
│   └── error.html          # 404 / 500 error page
│
├── static/
│   ├── css/
│   │   └── style.css       # All styles (dark theme, responsive)
│   └── js/
│       └── main.js         # Sidebar toggle, animations, lightbox
│
├── uploads/                # Uploaded & processed images (auto-created)
├── database/               # SQLite database file (auto-created)
│   └── wildlife.db
└── model/                  # YOLOv8 weights cached here after first run
    └── yolov8n.pt          # Downloaded automatically
```

---

## 🗄️ Database Schema

```sql
-- One row per uploaded image
CREATE TABLE uploads (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id        TEXT    NOT NULL UNIQUE,   -- short UUID prefix
    original_file    TEXT    NOT NULL,           -- saved filename
    processed_file   TEXT,                       -- annotated filename
    total_animals    INTEGER DEFAULT 0,
    upload_datetime  TEXT    NOT NULL,           -- 'YYYY-MM-DD HH:MM:SS'
    status           TEXT    DEFAULT 'processed'
);

-- One row per detected animal
CREATE TABLE detections (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id    TEXT    NOT NULL,    -- FK → uploads.upload_id
    animal_name  TEXT    NOT NULL,    -- e.g. 'Elephant'
    confidence   REAL    NOT NULL,    -- 0.0 – 1.0
    bbox_x1      REAL,               -- bounding box coordinates
    bbox_y1      REAL,
    bbox_x2      REAL,
    bbox_y2      REAL,
    FOREIGN KEY (upload_id) REFERENCES uploads(upload_id)
);
```

---

## ⚙️ Configuration

Edit the top of `app.py` to change these defaults:

| Setting              | Default       | Description                     |
|----------------------|---------------|---------------------------------|
| `SECRET_KEY`         | env var / string | Flask session secret key     |
| `MAX_CONTENT_LENGTH` | 16 MB         | Maximum upload file size        |
| Minimum confidence   | 30%           | Threshold for detections        |
| Demo users           | hardcoded     | Add a DB users table for prod   |

---

## 🧠 How Detection Works

1. User uploads an image via the web UI
2. Flask saves the file with a unique UUID prefix
3. `run_detection()` in `app.py` calls `ultralytics.YOLO` with `yolov8n.pt`
4. Results are filtered to animal COCO class IDs (14–23)
5. OpenCV draws colour-coded bounding boxes + labels on the image
6. The annotated image is saved as `detected_<original>.jpg`
7. All detections are inserted into SQLite

---

## 🐾 Detectable Species (COCO IDs)

| COCO ID | Animal   |
|---------|----------|
| 14      | Bird     |
| 15      | Cat      |
| 16      | Dog      |
| 17      | Horse    |
| 18      | Sheep    |
| 19      | Cow      |
| 20      | Elephant |
| 21      | Bear     |
| 22      | Zebra    |
| 23      | Giraffe  |

---

## 🌐 Deployment

This is a stateful Flask server (SQLite file + uploaded images on disk), so it needs a
host that runs a **persistent server process** — not a static-site or serverless host
like Vercel or Netlify. Recommended options:

### Render (easiest)
1. Push this project to a GitHub repo.
2. In Render, choose **New → Blueprint** and point it at the repo — `render.yaml` is
   auto-detected and configures everything.
3. Render generates `SESSION_SECRET` for you automatically.
4. Attach the persistent disk (already defined in `render.yaml`) so uploaded images
   and the SQLite DB survive restarts.

### Railway
1. Push to GitHub, then **New Project → Deploy from GitHub repo** in Railway.
2. Railway auto-detects `railway.json` and uses Nixpacks to build.
3. Add a `SESSION_SECRET` variable under the project's **Variables** tab.
4. Add a volume mounted at `/app/uploads` (and optionally `/app/database`) under
   **Settings → Volumes** so data persists across deploys.

### Docker (any host: Fly.io, a VPS, AWS/GCP/Azure, etc.)
```bash
docker build -t wildvision-ai .
docker run -p 5000:5000 --env-file .env -v $(pwd)/uploads:/app/uploads -v $(pwd)/database:/app/database wildvision-ai
```

### Vercel / Netlify
Not recommended — both are serverless/static platforms and don't support a
long-running process, writable local SQLite file, or persistent local uploads
folder. If you need serverless, you would need to swap SQLite for a hosted
Postgres/MySQL database and uploads for an object storage bucket (S3, R2, etc.),
which is a larger architectural change outside the scope of this export.

---

## 🩺 Troubleshooting

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'cv2'` | Reinstall the exact pinned version: `pip install opencv-python-headless==4.10.0.84`. Do not use `opencv-python` (non-headless) or `5.x` — see the warning in Quick Start. |
| App starts but sessions log you out immediately / randomly | Set a persistent `SESSION_SECRET` in `.env`. Without it, a random key is generated every restart. |
| First upload takes ~10-30s and then works | Expected — YOLOv8 downloads `yolov8n.pt` (~6 MB) on first use and caches it in `model/`. |
| `sqlite3.OperationalError: unable to open database file` | Ensure the `database/` folder exists and is writable; it's created automatically on first run via `init_db()`. |
| Uploaded images disappear after a redeploy (Render/Railway) | Attach a persistent volume/disk (already configured in `render.yaml`; see Railway instructions above) — container filesystems are ephemeral otherwise. |
| Port already in use locally | Change `PORT` in `.env`, or run `PORT=5001 python app.py`. |
| Werkzeug dev-server warning in production | Expected for `python app.py`; use `gunicorn` (see step 7 above) or the Procfile/Dockerfile for real deployments. |

---

## 📝 Notes

- The first detection download takes a few seconds while `yolov8n.pt` is fetched.
- For production, replace the hardcoded demo users with a database-backed user table.
- For GPU acceleration, install `torch` with CUDA support and set `device='cuda'` in `get_model()`.
- This project has no Replit-specific dependencies or APIs — it runs identically in
  VS Code, a plain terminal, Docker, or any standard Python hosting provider.

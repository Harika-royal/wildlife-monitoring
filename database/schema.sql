-- ============================================================
-- WildVision AI — SQLite Database Schema
-- ============================================================
-- Run this manually to inspect or recreate the schema.
-- The app creates tables automatically on startup via init_db().

-- One row per uploaded image
CREATE TABLE IF NOT EXISTS uploads (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id        TEXT    NOT NULL UNIQUE,   -- 8-char UUID prefix
    original_file    TEXT    NOT NULL,           -- saved on disk as uploads/<original_file>
    processed_file   TEXT,                       -- annotated image: uploads/<processed_file>
    total_animals    INTEGER DEFAULT 0,          -- count of detected animals
    upload_datetime  TEXT    NOT NULL,           -- 'YYYY-MM-DD HH:MM:SS'
    status           TEXT    DEFAULT 'processed'
);

-- One row per detected animal per image
CREATE TABLE IF NOT EXISTS detections (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id    TEXT    NOT NULL,    -- references uploads.upload_id
    animal_name  TEXT    NOT NULL,    -- 'Bird', 'Elephant', etc.
    confidence   REAL    NOT NULL,    -- detection confidence 0.0–1.0
    bbox_x1      REAL,               -- bounding box top-left x
    bbox_y1      REAL,               -- bounding box top-left y
    bbox_x2      REAL,               -- bounding box bottom-right x
    bbox_y2      REAL,               -- bounding box bottom-right y
    FOREIGN KEY (upload_id) REFERENCES uploads(upload_id)
);

-- Useful queries
-- SELECT * FROM uploads ORDER BY id DESC LIMIT 10;
-- SELECT animal_name, COUNT(*) as count FROM detections GROUP BY animal_name ORDER BY count DESC;
-- SELECT d.*, u.original_file, u.upload_datetime FROM detections d JOIN uploads u ON d.upload_id = u.upload_id;

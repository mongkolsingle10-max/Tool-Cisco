"""SQLite database for PacketLab AI project history, logs, and user preferences."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from models.exercise import ExerciseProject


def _default_db_path() -> Path:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        cand = exe_dir / "data"
        try:
            cand.mkdir(parents=True, exist_ok=True)
            probe = cand / ".write_test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return cand / "packetlab.db"
        except OSError:
            local = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PacketLabAI"
            local.mkdir(parents=True, exist_ok=True)
            return local / "packetlab.db"
    return Path(__file__).resolve().parent / "packetlab.db"


DEFAULT_DB_PATH = _default_db_path()


class ProjectDatabase:
    """Thread-safe SQLite store for exercises, settings, and generation logs."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    language TEXT NOT NULL DEFAULT 'en',
                    device_count INTEGER NOT NULL DEFAULT 0,
                    link_count INTEGER NOT NULL DEFAULT 0,
                    validation_status TEXT NOT NULL DEFAULT 'pending',
                    pkt_path TEXT DEFAULT '',
                    ai_provider TEXT DEFAULT 'offline_deterministic',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS activity_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT,
                    timestamp TEXT NOT NULL,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL
                );
                """
            )

    # --- Projects ---
    def save_project(self, project: ExerciseProject) -> None:
        now = datetime.now(timezone.utc).isoformat()
        project.updated_at = now
        val_status = "pending"
        if project.validation_report is not None:
            if project.validation_report.error_count > 0:
                val_status = "failed"
            elif project.validation_report.warning_count > 0:
                val_status = "warnings"
            else:
                val_status = "passed"
        pkt_path = project.export_paths.get("pkt", "")
        payload = project.model_dump_json()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (
                    id, name, mode, language, device_count, link_count,
                    validation_status, pkt_path, ai_provider, created_at, updated_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    mode = excluded.mode,
                    language = excluded.language,
                    device_count = excluded.device_count,
                    link_count = excluded.link_count,
                    validation_status = excluded.validation_status,
                    pkt_path = excluded.pkt_path,
                    ai_provider = excluded.ai_provider,
                    updated_at = excluded.updated_at,
                    payload_json = excluded.payload_json
                """,
                (
                    project.id,
                    project.name,
                    project.mode.value,
                    project.language,
                    len(project.devices),
                    len(project.links),
                    val_status,
                    pkt_path,
                    project.ai_provider_used,
                    project.created_at,
                    now,
                    payload,
                ),
            )

    def load_project(self, project_id: str) -> ExerciseProject | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
            if not row:
                return None
            return ExerciseProject.model_validate_json(row["payload_json"])

    def list_projects(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, name, mode, language, device_count, link_count,
                       validation_status, pkt_path, ai_provider, created_at, updated_at
                FROM projects
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_project(self, project_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            conn.execute("DELETE FROM activity_logs WHERE project_id = ?", (project_id,))

    def stats(self) -> dict[str, int]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
            passed = conn.execute(
                "SELECT COUNT(*) FROM projects WHERE validation_status = 'passed'"
            ).fetchone()[0]
            exported = conn.execute(
                "SELECT COUNT(*) FROM projects WHERE pkt_path != ''"
            ).fetchone()[0]
            devices = conn.execute(
                "SELECT COALESCE(SUM(device_count), 0) FROM projects"
            ).fetchone()[0]
            return {
                "total_projects": int(total),
                "validated_projects": int(passed),
                "exported_pkts": int(exported),
                "total_devices": int(devices),
            }

    # --- Settings ---
    def get_setting(self, key: str, default: Any = None) -> Any:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            if not row:
                return default
            try:
                return json.loads(row["value"])
            except Exception:
                return row["value"]

    def set_setting(self, key: str, value: Any) -> None:
        encoded = json.dumps(value)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, encoded),
            )

    def get_all_settings(self) -> dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            out: dict[str, Any] = {}
            for r in rows:
                try:
                    out[r["key"]] = json.loads(r["value"])
                except Exception:
                    out[r["key"]] = r["value"]
            return out

    # --- Activity Logs ---
    def add_log(self, message: str, level: str = "INFO", project_id: str | None = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO activity_logs (project_id, timestamp, level, message) VALUES (?, ?, ?, ?)",
                (project_id, now, level.upper(), message),
            )

    def get_logs(self, project_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if project_id:
                rows = conn.execute(
                    "SELECT timestamp, level, message FROM activity_logs WHERE project_id = ? ORDER BY id DESC LIMIT ?",
                    (project_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT timestamp, level, message FROM activity_logs ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [dict(r) for r in reversed(rows)]

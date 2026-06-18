import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional


ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "simulation_records.sqlite3"


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS simulation_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                metrics_json TEXT NOT NULL,
                params_json TEXT NOT NULL,
                final_frame_json TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT ''
            )
            """
        )


def list_records() -> List[Dict]:
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, name, created_at, updated_at, metrics_json, params_json, final_frame_json, notes
            FROM simulation_records
            ORDER BY id DESC
            """
        ).fetchall()
    return [_row_to_record(row) for row in rows]


def get_record(record_id: int) -> Optional[Dict]:
    init_db()
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT id, name, created_at, updated_at, metrics_json, params_json, final_frame_json, notes
            FROM simulation_records
            WHERE id = ?
            """,
            (record_id,),
        ).fetchone()
    return _row_to_record(row) if row else None


def create_record(payload: Dict) -> Dict:
    init_db()
    now = _now()
    name = payload.get("name") or _default_name(payload.get("finalFrame") or payload.get("final_frame") or {})
    metrics = payload.get("metrics") or (payload.get("finalFrame") or {}).get("metrics") or {}
    params = payload.get("params") or (payload.get("finalFrame") or {}).get("params") or {}
    final_frame = payload.get("finalFrame") or payload.get("final_frame") or {}
    notes = payload.get("notes") or ""
    with _connect() as conn:
        cursor = conn.execute(
            """
            INSERT INTO simulation_records
            (name, created_at, updated_at, metrics_json, params_json, final_frame_json, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                now,
                now,
                json.dumps(metrics, ensure_ascii=False),
                json.dumps(params, ensure_ascii=False),
                json.dumps(final_frame, ensure_ascii=False),
                notes,
            ),
        )
        record_id = cursor.lastrowid
    record = get_record(record_id)
    if record is None:
        raise RuntimeError("Record was not created")
    return record


def update_record(record_id: int, payload: Dict) -> Optional[Dict]:
    existing = get_record(record_id)
    if existing is None:
        return None

    name = payload.get("name", existing["name"])
    notes = payload.get("notes", existing["notes"])
    metrics = payload.get("metrics", existing["metrics"])
    params = payload.get("params", existing["params"])
    final_frame = payload.get("finalFrame", existing["finalFrame"])

    with _connect() as conn:
        conn.execute(
            """
            UPDATE simulation_records
            SET name = ?, notes = ?, metrics_json = ?, params_json = ?, final_frame_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                name,
                notes,
                json.dumps(metrics, ensure_ascii=False),
                json.dumps(params, ensure_ascii=False),
                json.dumps(final_frame, ensure_ascii=False),
                _now(),
                record_id,
            ),
        )
    return get_record(record_id)


def delete_record(record_id: int) -> bool:
    init_db()
    with _connect() as conn:
        cursor = conn.execute("DELETE FROM simulation_records WHERE id = ?", (record_id,))
    return cursor.rowcount > 0


def save_simulation_result(final_frame: Dict, notes: str = "auto saved") -> Dict:
    sim_id = final_frame.get("simulationId", "")
    name = f"Run {sim_id[:8] or _now()}"
    return create_record(
        {
            "name": name,
            "metrics": final_frame.get("metrics", {}),
            "params": final_frame.get("params", {}),
            "finalFrame": final_frame,
            "notes": notes,
        }
    )


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _row_to_record(row: sqlite3.Row) -> Dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
        "metrics": json.loads(row["metrics_json"]),
        "params": json.loads(row["params_json"]),
        "finalFrame": json.loads(row["final_frame_json"]),
        "notes": row["notes"],
    }


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _default_name(final_frame: Dict) -> str:
    sim_id = final_frame.get("simulationId", "")
    return f"Run {sim_id[:8]}" if sim_id else f"Run {_now()}"

"""SQLite storage for inspection results and reject/borderline image archival."""

from pathlib import Path
import sqlite3
import time
import cv2
import numpy as np


class InspectionStorage:
    def __init__(self, db_path: str | Path, save_dir: str | Path) -> None:
        self.db_path = Path(db_path)
        self.save_dir = Path(save_dir)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.save_dir.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS inspections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                ts REAL NOT NULL,
                verdict TEXT NOT NULL,
                reason TEXT NOT NULL,
                anomaly_score REAL NOT NULL,
                borderline INTEGER NOT NULL,
                latency_ms REAL NOT NULL,
                image_path TEXT
            )
            """
        )
        self._conn.commit()

    def record(
        self,
        item_id: int,
        verdict: str,
        reason: str,
        anomaly_score: float,
        borderline: bool,
        latency_ms: float,
        frame: np.ndarray | None = None,
        save_image: bool = False,
    ) -> str | None:
        img_path_str: str | None = None
        if save_image and frame is not None:
            fname = f"item_{item_id}_{verdict.lower()}_{int(time.time() * 1000)}.png"
            out_path = self.save_dir / fname
            cv2.imwrite(str(out_path), frame)
            img_path_str = str(out_path)

        self._conn.execute(
            """
            INSERT INTO inspections (item_id, ts, verdict, reason, anomaly_score, borderline, latency_ms, image_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (item_id, time.time(), verdict, reason, anomaly_score, int(borderline), latency_ms, img_path_str),
        )
        self._conn.commit()
        return img_path_str

    def fetch_recent(self, limit: int = 100) -> list[dict]:
        cur = self._conn.execute(
            "SELECT item_id, ts, verdict, reason, anomaly_score, borderline, latency_ms, image_path "
            "FROM inspections ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def close(self) -> None:
        self._conn.close()

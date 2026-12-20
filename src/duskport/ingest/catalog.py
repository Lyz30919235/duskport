"""SHA-256 完整性校验与 SQLite 本地游戏资产库。"""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

from duskport.models import EngineType, GameRecord, GameStatus, utc_now_iso


def compute_file_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def compute_dir_sha256(root: Path) -> str:
    """对目录内所有文件按相对路径排序计算确定性组合 SHA-256。"""
    h = hashlib.sha256()
    files = sorted(p for p in root.rglob("*") if p.is_file())
    for file_path in files:
        rel = file_path.relative_to(root).as_posix().encode("utf-8")
        h.update(rel)
        h.update(b"\0")
        h.update(compute_file_sha256(file_path).encode("ascii"))
        h.update(b"\n")
    return h.hexdigest()


def dir_size_bytes(root: Path) -> int:
    return sum(p.stat().st_size for p in root.rglob("*") if p.is_file())


class GameCatalog:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS games (
                    game_id     TEXT PRIMARY KEY,
                    title       TEXT NOT NULL,
                    source_path TEXT NOT NULL,
                    install_dir TEXT NOT NULL,
                    sha256      TEXT NOT NULL UNIQUE,
                    engine      TEXT NOT NULL DEFAULT 'unknown',
                    status      TEXT NOT NULL DEFAULT 'ingested',
                    size_bytes  INTEGER NOT NULL DEFAULT 0,
                    created_at  TEXT NOT NULL,
                    updated_at  TEXT NOT NULL
                )
                """
            )
            conn.commit()

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> GameRecord:
        return GameRecord(
            game_id=row["game_id"],
            title=row["title"],
            source_path=row["source_path"],
            install_dir=row["install_dir"],
            sha256=row["sha256"],
            engine=EngineType(row["engine"]),
            status=GameStatus(row["status"]),
            size_bytes=row["size_bytes"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def find_by_sha256(self, sha256: str) -> GameRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM games WHERE sha256 = ?", (sha256,)).fetchone()
        return self._row_to_record(row) if row else None

    def get_game(self, game_id: str) -> GameRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        return self._row_to_record(row) if row else None

    def list_games(self) -> list[GameRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM games ORDER BY created_at DESC").fetchall()
        return [self._row_to_record(r) for r in rows]

    def register_game(
        self,
        game_id: str,
        title: str,
        source_path: str,
        install_dir: str,
        sha256: str,
        size_bytes: int,
        engine: EngineType = EngineType.UNKNOWN,
        status: GameStatus = GameStatus.INGESTED,
    ) -> GameRecord:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO games (
                    game_id, title, source_path, install_dir, sha256,
                    engine, status, size_bytes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    game_id,
                    title,
                    source_path,
                    install_dir,
                    sha256,
                    engine.value,
                    status.value,
                    size_bytes,
                    now,
                    now,
                ),
            )
            conn.commit()
        rec = self.get_game(game_id)
        assert rec is not None
        return rec

    def update_game(
        self,
        game_id: str,
        *,
        engine: EngineType | None = None,
        status: GameStatus | None = None,
        title: str | None = None,
        size_bytes: int | None = None,
    ) -> GameRecord:
        existing = self.get_game(game_id)
        if existing is None:
            raise KeyError(f"资产库中未找到游戏：{game_id}")
        now = utc_now_iso()
        new_engine = engine or existing.engine
        new_status = status or existing.status
        new_title = title if title is not None else existing.title
        new_size = size_bytes if size_bytes is not None else existing.size_bytes
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE games
                SET engine = ?, status = ?, title = ?, size_bytes = ?, updated_at = ?
                WHERE game_id = ?
                """,
                (new_engine.value, new_status.value, new_title, new_size, now, game_id),
            )
            conn.commit()
        updated = self.get_game(game_id)
        assert updated is not None
        return updated

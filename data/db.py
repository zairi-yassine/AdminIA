from contextlib import contextmanager
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "sessions.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def db_connection():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id           TEXT PRIMARY KEY,
                created_at   DATETIME NOT NULL,
                updated_at   DATETIME NOT NULL,
                procedure_id TEXT,
                status       TEXT DEFAULT 'active',
                agent_state  TEXT
            );

            CREATE TABLE IF NOT EXISTS messages (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT    NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                role       TEXT    NOT NULL,
                content    TEXT    NOT NULL,
                timestamp  DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS collected_info (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id  TEXT    NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                step_id     INTEGER NOT NULL,
                field_key   TEXT    NOT NULL,
                field_value TEXT    NOT NULL,
                recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS steps_progress (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id   TEXT    NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                step_id      INTEGER NOT NULL,
                step_title   TEXT    NOT NULL,
                status       TEXT    DEFAULT 'pending',
                started_at   DATETIME,
                completed_at DATETIME
            );
        """)
        columns = {row[1] for row in cursor.execute("PRAGMA table_info(sessions)")}
        if "agent_state" not in columns:
            cursor.execute("ALTER TABLE sessions ADD COLUMN agent_state TEXT")


if __name__ == "__main__":
    init_db()
    print(f"Base de données initialisée : {DB_PATH}")

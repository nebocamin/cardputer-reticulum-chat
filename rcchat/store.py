import os
import sqlite3
import threading

from .config import normalize_peer


class MessageStore:
    """Small SQLite-backed chat history.

    One row per message, keyed by the peer address.  The schema is
    intentionally tiny so it can be inspected and repaired with the sqlite3
    CLI on the device.
    """

    def __init__(self, path):
        self.path = os.path.abspath(os.path.expanduser(path))
        self.lock = threading.RLock()
        parent = os.path.dirname(self.path)
        if parent:
            os.makedirs(parent, mode=0o700, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id     INTEGER PRIMARY KEY AUTOINCREMENT,
                peer   TEXT NOT NULL,
                dir    TEXT NOT NULL,
                text   TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT '',
                ts     REAL NOT NULL
            )
            """
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS messages_peer_ts ON messages(peer, ts)"
        )
        # A restart cancels everything that was still in flight.
        self._conn.execute(
            "UPDATE messages SET status = 'failed' "
            "WHERE status IN ('sending', 'queued')"
        )
        self._conn.commit()
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def add(self, peer, direction, text, status, ts):
        peer = normalize_peer(peer)
        with self.lock:
            cursor = self._conn.execute(
                "INSERT INTO messages(peer, dir, text, status, ts) VALUES(?,?,?,?,?)",
                (peer, direction, text, status or "", float(ts)),
            )
            self._conn.commit()
            return cursor.lastrowid

    def update_status(self, message_id, status):
        if message_id is None or message_id <= 0:
            return
        with self.lock:
            self._conn.execute(
                "UPDATE messages SET status = ? WHERE id = ?",
                (status or "", int(message_id)),
            )
            self._conn.commit()

    def load(self, peer, limit=400):
        peer = normalize_peer(peer)
        with self.lock:
            rows = self._conn.execute(
                """
                SELECT id, peer, dir, text, status, ts
                FROM messages WHERE peer = ?
                ORDER BY ts DESC, id DESC LIMIT ?
                """,
                (peer, int(limit)),
            ).fetchall()
        rows.reverse()
        return [
            {
                "id": row[0],
                "peer": row[1],
                "dir": row[2],
                "text": row[3],
                "status": row[4],
                "ts": row[5],
            }
            for row in rows
        ]

    def clear(self, peer):
        peer = normalize_peer(peer)
        with self.lock:
            self._conn.execute("DELETE FROM messages WHERE peer = ?", (peer,))
            self._conn.commit()

    def trim(self, peer, keep=800):
        peer = normalize_peer(peer)
        with self.lock:
            self._conn.execute(
                """
                DELETE FROM messages
                WHERE peer = ? AND id NOT IN (
                    SELECT id FROM messages WHERE peer = ?
                    ORDER BY ts DESC, id DESC LIMIT ?
                )
                """,
                (peer, peer, int(keep)),
            )
            self._conn.commit()

    def close(self):
        with self.lock:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass

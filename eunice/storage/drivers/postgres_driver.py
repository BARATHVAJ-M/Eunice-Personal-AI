"""PostgreSQL Driver Implementation for Remote/Enterprise Deployments."""
from contextlib import contextmanager
import threading
from typing import Any, Dict, Iterator, List, Optional, Set

from eunice.storage.contracts.base_driver import IDatabaseDriver


def _translate_qmarks(query: str) -> str:
    """
    Translates DB-API qmark (?) placeholders to psycopg (%s),
    respecting SQL '' escaped quotes and escaping literal % as %% everywhere.
    """
    out: List[str] = []
    in_single = False
    i = 0
    length = len(query)
    while i < length:
        ch = query[i]
        if ch == "'":
            out.append(ch)
            if in_single and i + 1 < length and query[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_single = not in_single
        elif ch == "?" and not in_single:
            out.append("%s")
        elif ch == "%":
            out.append("%%")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class PostgresDriver(IDatabaseDriver):
    """Thread-safe PostgreSQL adapter powered by psycopg (loaded only when DATABASE_URL uses Postgres)."""

    @property
    def dialect(self) -> str:
        return "postgresql"

    def __init__(self, dsn: str):
        self.dsn = dsn
        self._local = threading.local()
        self._lock = threading.Lock()
        self._open_connections: Set[Any] = set()

    def connect(self) -> Any:
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL DATABASE_URL configured, but 'psycopg' is not installed. "
                "Install it with: uv pip install 'psycopg[binary]>=3.2.0'"
            ) from exc

        conn = getattr(self._local, "conn", None)
        if conn is None or getattr(conn, "closed", False):
            conn = psycopg.connect(self.dsn, row_factory=dict_row)
            self._local.conn = conn
            with self._lock:
                self._open_connections.add(conn)
        return conn

    def disconnect(self) -> None:
        with self._lock:
            conns = list(self._open_connections)
            self._open_connections.clear()
        for conn in conns:
            try:
                if not getattr(conn, "closed", False):
                    conn.close()
            except Exception:
                pass
        self._local.conn = None

    @contextmanager
    def transaction(self, immediate: bool = False) -> Iterator[None]:
        conn = self.connect()
        depth = getattr(self._local, "tx_depth", 0)
        self._local.tx_depth = depth + 1
        try:
            yield
            if self._local.tx_depth == 1:
                conn.commit()
        except Exception:
            if self._local.tx_depth == 1:
                try:
                    conn.rollback()
                except Exception:
                    pass
            raise
        finally:
            self._local.tx_depth = max(0, getattr(self._local, "tx_depth", 1) - 1)

    def execute(self, query: str, parameters: tuple = ()) -> int:
        conn = self.connect()
        in_tx = getattr(self._local, "tx_depth", 0) > 0
        pg_query = _translate_qmarks(query)
        try:
            with conn.cursor() as cur:
                cur.execute(pg_query, parameters)
                rowcount = cur.rowcount or 0
            if not in_tx:
                conn.commit()
            return rowcount
        except Exception:
            if not in_tx:
                try:
                    conn.rollback()
                except Exception:
                    pass
            raise

    def fetch_all(self, query: str, parameters: tuple = ()) -> List[Dict[str, Any]]:
        conn = self.connect()
        in_tx = getattr(self._local, "tx_depth", 0) > 0
        pg_query = _translate_qmarks(query)
        try:
            with conn.cursor() as cur:
                cur.execute(pg_query, parameters)
                rows = cur.fetchall()
            if not in_tx:
                conn.commit()
            return [dict(r) for r in rows]
        except Exception:
            if not in_tx:
                try:
                    conn.rollback()
                except Exception:
                    pass
            raise

    def fetch_one(self, query: str, parameters: tuple = ()) -> Optional[Dict[str, Any]]:
        conn = self.connect()
        in_tx = getattr(self._local, "tx_depth", 0) > 0
        pg_query = _translate_qmarks(query)
        try:
            with conn.cursor() as cur:
                cur.execute(pg_query, parameters)
                row = cur.fetchone()
            if not in_tx:
                conn.commit()
            return dict(row) if row else None
        except Exception:
            if not in_tx:
                try:
                    conn.rollback()
                except Exception:
                    pass
            raise

"""High-performance SQLite driver with WAL mode, bounded LifoQueue pool, and atomic transactions."""
from contextlib import contextmanager
import os
import queue
import sqlite3
import threading
from typing import Any, Dict, Iterator, List, Optional, Set
from eunice.storage.contracts.base_driver import IDatabaseDriver


class SQLiteDriver(IDatabaseDriver):
    """Thread-safe SQLite driver with bounded connection pooling for concurrent async workloads."""

    @property
    def dialect(self) -> str:
        return "sqlite"

    def __init__(self, db_path: str, max_pool_size: int = 4):
        self.db_path = db_path
        self._is_memory = db_path == ":memory:"
        self._max_pool_size = max(1, int(max_pool_size))
        if not self._is_memory:
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._local = threading.local()
        self._lock = threading.RLock()
        self._pool: queue.LifoQueue[sqlite3.Connection] = queue.LifoQueue(maxsize=self._max_pool_size)
        self._pool_slots = threading.BoundedSemaphore(self._max_pool_size)
        self._open_connections: Set[sqlite3.Connection] = set()
        self._shared_mem_conn: Optional[sqlite3.Connection] = None

    def _open_new_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        if not self._is_memory:
            conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        conn.execute("PRAGMA cache_size = -16000;")
        with self._lock:
            self._open_connections.add(conn)
        return conn

    @contextmanager
    def _acquire_connection(self) -> Iterator[sqlite3.Connection]:
        if self._is_memory:
            with self._lock:
                if self._shared_mem_conn is None:
                    self._shared_mem_conn = self._open_new_connection()
                yield self._shared_mem_conn
            return

        active_tx_conn = getattr(self._local, "tx_conn", None)
        if active_tx_conn is not None:
            yield active_tx_conn
            return

        if not self._pool_slots.acquire(timeout=30.0):
            raise TimeoutError("Timed out waiting for a pooled SQLite connection.")

        conn: Optional[sqlite3.Connection] = None
        try:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                conn = self._open_new_connection()
            yield conn
        finally:
            if conn is not None:
                try:
                    self._pool.put_nowait(conn)
                except queue.Full:
                    with self._lock:
                        self._open_connections.discard(conn)
                    try:
                        conn.close()
                    except Exception:
                        pass
            self._pool_slots.release()

    def connect(self) -> sqlite3.Connection:
        if self._is_memory:
            with self._lock:
                if self._shared_mem_conn is None:
                    self._shared_mem_conn = self._open_new_connection()
                return self._shared_mem_conn
        active_tx_conn = getattr(self._local, "tx_conn", None)
        if active_tx_conn is not None:
            return active_tx_conn
        try:
            conn = self._pool.get_nowait()
            try:
                self._pool.put_nowait(conn)
            except queue.Full:
                pass
            return conn
        except queue.Empty:
            return self._open_new_connection()

    def disconnect(self) -> None:
        while True:
            try:
                self._pool.get_nowait()
            except queue.Empty:
                break
        with self._lock:
            conns = list(self._open_connections)
            self._open_connections.clear()
            self._shared_mem_conn = None
        for idx, conn in enumerate(conns):
            if idx == 0:
                try:
                    conn.execute("PRAGMA optimize;")
                    if not self._is_memory:
                        conn.execute("PRAGMA wal_checkpoint(PASSIVE);")
                except Exception:
                    pass
            try:
                conn.close()
            except Exception:
                pass
        self._local.tx_conn = None
        self._local.tx_depth = 0

    @contextmanager
    def transaction(self, immediate: bool = False) -> Iterator[None]:
        depth = getattr(self._local, "tx_depth", 0)
        if depth > 0:
            self._local.tx_depth = depth + 1
            try:
                yield
            finally:
                self._local.tx_depth = max(0, getattr(self._local, "tx_depth", 1) - 1)
            return

        with self._acquire_connection() as conn:
            self._local.tx_conn = conn
            self._local.tx_depth = 1
            if immediate and not conn.in_transaction:
                conn.execute("BEGIN IMMEDIATE;")
            try:
                yield
                if conn.in_transaction:
                    conn.commit()
            except Exception:
                if conn.in_transaction:
                    conn.rollback()
                raise
            finally:
                self._local.tx_depth = 0
                self._local.tx_conn = None

    def execute(self, query: str, parameters: tuple = ()) -> int:
        in_tx = getattr(self._local, "tx_depth", 0) > 0
        with self._acquire_connection() as conn:
            if self._is_memory:
                with self._lock:
                    cursor = conn.execute(query, parameters)
                    if not in_tx:
                        conn.commit()
                    return cursor.rowcount
            cursor = conn.execute(query, parameters)
            if not in_tx:
                conn.commit()
            return cursor.rowcount

    def execute_script(self, script: str) -> None:
        """Executes a multi-statement DDL script cleanly using SQLite's native executescript."""
        with self._acquire_connection() as conn:
            if self._is_memory:
                with self._lock:
                    conn.executescript(script)
                return
            conn.executescript(script)

    def fetch_all(self, query: str, parameters: tuple = ()) -> List[Dict[str, Any]]:
        with self._acquire_connection() as conn:
            if self._is_memory:
                with self._lock:
                    rows = conn.execute(query, parameters).fetchall()
                    return [dict(row) for row in rows]
            rows = conn.execute(query, parameters).fetchall()
            return [dict(row) for row in rows]

    def fetch_one(self, query: str, parameters: tuple = ()) -> Optional[Dict[str, Any]]:
        with self._acquire_connection() as conn:
            if self._is_memory:
                with self._lock:
                    row = conn.execute(query, parameters).fetchone()
                    return dict(row) if row else None
            row = conn.execute(query, parameters).fetchone()
            return dict(row) if row else None

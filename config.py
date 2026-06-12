# config.py
# ─────────────────────────────────────────────────────────────────────────────
# Centralized Configuration & Database Connection Pool Matrix
# ─────────────────────────────────────────────────────────────────────────────

import os
import threading
import sqlite3

# ==========================================
# NETWORK & PORTS
# ==========================================
SWITCH_HOST = '127.0.0.1'
SWITCH_PORT = 65432
SCL_HOST = '127.0.0.1'
SCL_PORT = 65433
UI_HOST = '127.0.0.1'
UI_PORT = 7860

# ==========================================
# TIMEOUTS & THRESHOLDS
# ==========================================
HEARTBEAT_TIMEOUT = 20.0
STARTUP_WINDOW = 60.0
MAX_MISSED_PULSES = 3
SANDBOX_TIMEOUT = 15
SWARM_MAX_CYCLES = 6

# ==========================================
# MODEL IDENTIFIERS
# ==========================================
GEMINI_FAST_MODEL = 'gemini-2.5-flash'
GEMINI_REASONING_MODEL = 'gemini-2.5-pro'
EMBEDDING_MODEL = 'text-embedding-004'
LOCAL_SECURITY_MODEL = 'llama3'
LOCAL_SUMMARY_MODEL = 'qwen3:8b'

# ==========================================
# DATABASE CONNECTION POOLING
# ==========================================
DB_PATH = os.path.join(os.path.dirname(__file__), "swarm_core.db")

_local_storage = threading.local()
_db_lock = threading.Lock()

def get_db_connection():
    """
    Thread-local SQLite connection pool.
    Prevents opening/closing the DB on every single read/write,
    drastically reducing disk I/O overhead while maintaining WAL-mode concurrency.
    """
    if not hasattr(_local_storage, "conn"):
        _local_storage.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _local_storage.conn.execute("PRAGMA journal_mode=WAL;")
    return _local_storage.conn

def get_db_lock():
    """Returns the global database mutex lock."""
    return _db_lock
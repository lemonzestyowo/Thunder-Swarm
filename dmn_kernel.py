# dmn_kernel.py
import time
import sqlite3
import os
import socket
from datetime import datetime

# --- OTel TELEMETRY INTEGRATION FOR ACCURATE INSIGHTS ---
try:
    from telemetry import swarm_tracer, swarm_logger
    from opentelemetry.trace import StatusCode
except ImportError:
    swarm_tracer = None
    swarm_logger = None

def _log_info(msg):
    if swarm_logger:
        swarm_logger.info(f"[DMN KERNEL] {msg}")
    else:
        print(f"🧠 [DMN KERNEL] {msg}")

def _log_error(msg):
    if swarm_logger:
        swarm_logger.error(f"[DMN KERNEL] ERROR: {msg}")
    else:
        print(f"🧠 [DMN KERNEL] 🛑 ERROR: {msg}")

def pulse_watchdog(host='127.0.0.1', port=65432):
    """Sends a heartbeat to the Dead Man's Switch to prevent isolation protocols."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(2.0)
            s.connect((host, port))
            s.sendall(b"DMN_HEARTBEAT_ALIVE")
            return True
    except Exception:
        # Fails silently to prevent log spam if the switch is intentionally offline
        return False

# ====================================================================
# 🧹 CORE INSIGHT MAINTENANCE TASKS
# ====================================================================
def optimize_database_storage(db_path, db_lock, system_is_idle):
    """Runs a vacuum and optimization cycle on the SQLite cluster database."""
    if not system_is_idle.is_set():
        return False

    _log_info("Executing database structural maintenance loop...")
    
    with db_lock:
        if not system_is_idle.is_set():
            return False
            
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # 🛠️ SELF-HEALING SCHEMA CHECK:
            # Check if the 'edges' table is missing a tracking column for timestamps.
            cursor.execute("PRAGMA table_info(edges);")
            columns = [col[1] for col in cursor.fetchall()]
            
            if 'timestamp' not in columns:
                _log_info("Altering 'edges' schema: Injecting local-time 'timestamp' tracking column.")
                # FIX: Add the column without a dynamic non-constant default expression to bypass SQLite limits
                cursor.execute("ALTER TABLE edges ADD COLUMN timestamp TEXT;")
                conn.commit()
            
            # BACKFILL: Automatically populate local time for any rows missing a timestamp
            # This handles historical entries and any new entries written without an explicit timestamp
            cursor.execute("UPDATE edges SET timestamp = datetime('now', 'localtime') WHERE timestamp IS NULL;")
            
            # 🧹 PURGE TASK: Clean out day-old transient logs relative to your computer's local clock
            cursor.execute("""
                DELETE FROM edges 
                WHERE predicate = 'TRANSIENT_LOG' 
                AND timestamp < datetime('now', 'localtime', '-1 day')
            """)
            
            cursor.execute("ANALYZE;")
            
            conn.commit()
            conn.close()
            _log_info("Database indexing optimization complete.")
            return True
        except Exception as e:
            _log_error(f"Storage optimization pass threw an exception: {e}")
            return False

def audit_epistemic_graph_anomalies(db_path, db_lock, system_is_idle):
    """Scans the database structural relationships for orphaned mindsets or missing vectors."""
    if not system_is_idle.is_set():
        return False

    _log_info("Auditing operational graph schemas for invalid links...")
    
    with db_lock:
        if not system_is_idle.is_set():
            return False
            
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT DISTINCT target FROM edges 
                WHERE target NOT IN (SELECT name FROM agents);
            """)
            orphans = cursor.fetchall()
            
            if orphans:
                _log_info(f"Found {len(orphans)} detached node targets. Injecting safe defaults...")
                for (orphan_node,) in orphans:
                    if not system_is_idle.is_set():
                        conn.close()
                        return False
                    cursor.execute(
                        "INSERT OR IGNORE INTO agents (name, instruction, weight, use_count) VALUES (?, 'Evolved baseline mindset stub.', 1.0, 0)",
                        (orphan_node,)
                    )
                conn.commit()
            
            conn.close()
            _log_info("Epistemic graph integrity verification complete.")
            return True
        except Exception as e:
            _log_error(f"Graph schema audit exception: {e}")
            return False

# ====================================================================
# ⚙️ CENTRAL BACKGROUND EXECUTION LOOP
# ====================================================================
def start_dmn_loop(system_is_idle, db_lock, db_path, cycle_interval_seconds=10):
    """
    Main background continuous run loop for the Default Mode Network.
    Monitors system state via thread event flags and executes micro-maintenance.
    """
    _log_info("DMN Engine online. Standing by for initial runtime idle window.")
    
    last_db_optimization_time = 0
    optimization_cooldown = 300  

    while True:
        try:
            system_is_idle.wait()
            
            if not system_is_idle.is_set():
                continue

            current_time = time.time()
            
            if swarm_tracer:
                with swarm_tracer.start_as_current_span("DMN_BACKGROUND_REST_CYCLE") as span:
                    # Python's datetime.now() naturally utilizes your computer's local clock parameters
                    span.set_attribute("dmn.activation_time", datetime.now().isoformat())
                    
                    if (current_time - last_db_optimization_time) > optimization_cooldown:
                        if optimize_database_storage(db_path, db_lock, system_is_idle):
                            last_db_optimization_time = current_time
                            
                    if system_is_idle.is_set():
                        audit_epistemic_graph_anomalies(db_path, db_lock, system_is_idle)
                        
                    span.set_status(StatusCode.OK)
            else:
                if (current_time - last_db_optimization_time) > optimization_cooldown:
                    if optimize_database_storage(db_path, db_lock, system_is_idle):
                        last_db_optimization_time = current_time
                
                if system_is_idle.is_set():
                    audit_epistemic_graph_anomalies(db_path, db_lock, system_is_idle)

            # Sleep and heartbeat loop
            for i in range(cycle_interval_seconds):
                if not system_is_idle.is_set():
                    _log_info("User query interaction detected. DMN backing off immediately.")
                    break
                
                # Pulse the Dead Man's Switch every 5 seconds while resting
                if i % 5 == 0:
                    pulse_watchdog()
                    
                time.sleep(1)

        except Exception as e:
            _log_error(f"Fatal crash inside background daemon execution loop: {e}")
            time.sleep(5)
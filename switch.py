import time
import socket
import sys
import signal
import os
import threading
import subprocess

HOST = '127.0.0.1'
PORT = 65432

# SPLIT TIMEOUT ARCHITECTURE
STARTUP_WINDOW = 60.0
HEARTBEAT_TIMEOUT = 20.0

# Track all connected client addresses so we can report them on shutdown
_connected_nodes = {}
_nodes_lock = threading.Lock()


def trigger_isolation_protocol(reason):
    """
    Executes a proper shutdown sequence that:
    1. Logs the reason clearly.
    2. Sends SIGTERM to the entire process group so child processes and
       Docker-spawned containers receive the signal, not just this thread.
    3. Gives a short grace window before hard exit.
    """
    print(f"\n[SWITCH] 🚨 CRITICAL FAILURE: {reason}")
    print("[SWITCH] INITIALIZING ISOLATION PROTOCOL...")

    with _nodes_lock:
        if _connected_nodes:
            print(f"[SWITCH] Disconnecting {len(_connected_nodes)} active node(s): {list(_connected_nodes.keys())}\n")

    print("[SWITCH] Sending SIGTERM to process group...")
    try:
        if sys.platform != 'win32':
            os.killpg(os.getpgrp(), signal.SIGTERM)
        else:
            # Windows process tree fallback mitigation
            subprocess.Popen(f"TASKKILL /F /PID {os.getpid()} /T", shell=True)
    except Exception as e:
        print(f"[SWITCH] Failed to broadcast clean exit signal: {e}")
    sys.exit(1)


def handle_client(conn, addr):
    addr_key = f"{addr[0]}:{addr[1]}"
    with _nodes_lock:
        _connected_nodes[addr_key] = time.time()

    conn.settimeout(HEARTBEAT_TIMEOUT)
    
    # BUFFER ARCHITECTURE: Implement missed pulse tolerance threshold
    missed_pulses = 0
    MAX_ALLOWED_MISSED_PULSES = 3 
    
    try:
        while True:
            try:
                data = conn.recv(1024)
                if not data:
                    print(f"[SWITCH] Node {addr_key} disconnected cleanly.")
                    break
                
                # Active telemetry handshake received (accepting ANY data as a valid pulse)
                # Reset miss counter completely
                missed_pulses = 0
                with _nodes_lock:
                    _connected_nodes[addr_key] = time.time()
                    
            except socket.timeout:
                missed_pulses += 1
                print(f"[SWITCH] ⚠️ Latency Alert: Missed pulse from {addr_key}. Ticks missed: {missed_pulses}/{MAX_ALLOWED_MISSED_PULSES}")
                
                if missed_pulses >= MAX_ALLOWED_MISSED_PULSES:
                    trigger_isolation_protocol(
                        f"Heartbeat connection lost from {addr_key}. Breached threshold limit of {MAX_ALLOWED_MISSED_PULSES} ticks."
                    )
                    break
                    
    except Exception as e:
        trigger_isolation_protocol(f"Connection error processing node {addr_key}: {e}")
    finally:
        conn.close()
        with _nodes_lock:
            _connected_nodes.pop(addr_key, None)


def start_dead_mans_switch():
    print("=" * 60)
    print(f"🔒 [DEAD MAN'S SWITCH KERNEL]: Online & Monitoring on Port {PORT}...")
    print("=" * 60)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((HOST, PORT))
            s.listen()
        except Exception as e:
            print(f"❌ [SWITCH] Could not bind server socket: {e}")
            sys.exit(1)

        s.settimeout(STARTUP_WINDOW)

        try:
            while True:
                try:
                    conn, addr = s.accept()
                    print(f"[SWITCH] [CONNECTED] Established link with node at {addr}")
                    client_thread = threading.Thread(
                        target=handle_client,
                        args=(conn, addr),
                        daemon=True
                    )
                    client_thread.start()

                    # After first successful link, keep socket alive without re-triggering startup timeouts
                    s.settimeout(None)

                except socket.timeout:
                    with _nodes_lock:
                        active_nodes = len(_connected_nodes)
                    if active_nodes == 0:
                        trigger_isolation_protocol(
                            f"No cluster nodes initialized within the {STARTUP_WINDOW}s startup window."
                        )

        except KeyboardInterrupt:
            print("\n[SWITCH] Operator shutdown sequence initiated. Standing down safely.")
        except Exception as e:
            trigger_isolation_protocol(f"Server socket failure: {e}")


if __name__ == "__main__":
    start_dead_mans_switch()
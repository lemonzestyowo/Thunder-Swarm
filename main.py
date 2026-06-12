# main.py
# ─────────────────────────────────────────────────────────────────────────────
# RESTORED: CLI entry point for the Thunder Swarm framework.
# Acts as a lightweight REPL wrapper and runs the heartbeat daemon.
# NOTE: SCL Enclave routing and signature verification are handled natively
# inside gem_master.py to protect the kernel regardless of the entry point.
# ─────────────────────────────────────────────────────────────────────────────

import os
import sys
import time
import socket
import threading

# --- FAIL LOUD ENVIRONMENT VALIDATION ---
# Must run before any downstream modules attempt to initialize
if not os.environ.get("GEMINI_API_KEY"):
    print("=" * 60, file=sys.stderr)
    print("🚨 [CRITICAL ERROR]: GEMINI_API_KEY environment variable is not set.", file=sys.stderr)
    print("=" * 60, file=sys.stderr)
    sys.exit(1)

import config
from gem_master import run_evolving_swarm


# ─── DEAD MAN'S SWITCH HEARTBEAT (with reconnect backoff) ────────────────────
def heartbeat_sender():
    """
    Maintains the dead man's switch lifecycle connection.
    Implements exponential backoff to handle temporary socket drops.
    """
    backoff = 1.0
    max_backoff = 8.0

    while True:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.connect((config.SWITCH_HOST, config.SWITCH_PORT))
                backoff = 1.0  # Reset backoff on successful connection
                while True:
                    s.sendall(b"HEARTBEAT_PULSE_OK\n")
                    time.sleep(2)
        except Exception:
            pass  # The switch warns independently if pulses exceed threshold

        time.sleep(backoff)
        backoff = min(backoff * 2, max_backoff)


# ─── CLI REPL LOOP ───────────────────────────────────────────────────────────
def main():
    print("=" * 60)
    print("⚡ THUNDER SWARM ORCHESTRATOR - CLI INTERFACE")
    print("=" * 60)
    print("System Launch Requirements:")
    print(" 1. scl_service.py (Enclave) must be running on port 65433")
    print(" 2. switch.py (Dead Man's Switch) must be running")
    print("-" * 60)
    
    # Start heartbeat daemon in the background
    threading.Thread(target=heartbeat_sender, daemon=True).start()
    
    while True:
        try:
            user_input = input("\nEnter command (or 'exit' to quit): ").strip()
            if not user_input:
                continue
            if user_input.lower() == 'exit':
                print("Shutting down core gracefully...")
                break
                
            print("\n" + "-" * 40)
            
            # Dispatch directly to the orchestrator.
            # run_evolving_swarm inherently handles the SCL Enclave gate and signature verification!
            result = run_evolving_swarm(user_input)
            
            print("\n--- FINAL SWARM OUTPUT ---")
            print(result)
            print("-" * 40)
            
        except KeyboardInterrupt:
            print("\nShutting down core gracefully...")
            break
        except Exception as e:
            print(f"\n🚨 [CRITICAL RUNTIME ERROR]: {e}")

if __name__ == "__main__":
    main()
# swarm_hands.py
# ─────────────────────────────────────────────────────────────────────────────
# Hardened Docker Execution Sandbox and Self-Evolution Stage Manager.
# UPDATED: Enforces strict birth-certificate parsing, volume-mounted sandbox 
# containment, and an explicit out-of-band human approval gate.
# ─────────────────────────────────────────────────────────────────────────────

import os
import shutil
import docker
import io
import re
import json
from datetime import datetime

WORKSPACE_DIR = "./philosophical_entries"
STAGING_DIR = "./staging_output"
STAGED_AGENTS_DIR = "./staged_agents"
ACTIVE_AGENTS_DIR = "./active_agents"

# Custom local tag to ensure dependencies are present
SANDBOX_IMAGE_TAG = "swarm_sandbox:latest"

class SwarmHands:
    def __init__(self):
        # Establish core operational directories
        for folder in [WORKSPACE_DIR, STAGING_DIR, STAGED_AGENTS_DIR, ACTIVE_AGENTS_DIR]:
            os.makedirs(folder, exist_ok=True)
            
        # Hook directly into local Docker engine daemon
        try:
            self.docker_client = docker.from_env()
            print("🦾 [HANDS CORE] Secure interface link to Docker daemon established.")
            self._ensure_sandbox_image()
        except Exception as e:
            self.docker_client = None
            print(f"⚠️ [HANDS CORE WARNING] Docker engine unreachable. Sandbox execution paused. Error: {e}")

    def _ensure_sandbox_image(self):
        """Self-healing function to ensure the sandbox has telemetry dependencies."""
        try:
            self.docker_client.images.get(SANDBOX_IMAGE_TAG)
        except docker.errors.ImageNotFound:
            print(f"⚙️ [HANDS CORE] Building local immutable sandbox image '{SANDBOX_IMAGE_TAG}'...")
            dockerfile = io.BytesIO(b'''
                FROM python:3.11-slim
                RUN pip install --no-cache-dir opentelemetry-api opentelemetry-sdk opentelemetry-exporter-otlp
                RUN useradd -m swarmuser
                USER swarmuser
            ''')
            self.docker_client.images.build(fileobj=dockerfile, tag=SANDBOX_IMAGE_TAG, rm=True)
            print(f"✅ [HANDS CORE] Sandbox base image '{SANDBOX_IMAGE_TAG}' compiled.")

    def run_in_sandbox(self, file_path: str, timeout_seconds: int = 15) -> dict:
        """Executes a mounted python script in a strictly containerized cap-dropped sandbox."""
        if not self.docker_client:
            return {"status": "SYSTEM_FAULT", "error": "Docker engine offline."}
            
        absolute_host_path = os.path.abspath(file_path)
        volumes = {
            absolute_host_path: {'bind': '/app/run_target.py', 'mode': 'ro'}
        }
        
        container_command = ["timeout", str(timeout_seconds), "python", "/app/run_target.py"]

        try:
            container = self.docker_client.containers.run(
                image=SANDBOX_IMAGE_TAG,
                command=container_command,
                volumes=volumes,
                network_disabled=True,
                mem_limit="128m",
                nano_cpus=500000000,  # Cap at exactly 0.5 CPU cores max
                cap_drop=["ALL"],
                read_only=True,
                detach=True
            )
            
            result = container.wait(timeout=timeout_seconds + 5)
            exit_code = result.get("StatusCode", 0)
            
            logs_stdout = container.logs(stdout=True, stderr=False).decode('utf-8', errors='ignore')
            logs_stderr = container.logs(stdout=False, stderr=True).decode('utf-8', errors='ignore')
            container.remove(force=True)
            
            status = "COMPLETED" if exit_code == 0 else "CRASHED"
            return {
                "status": status,
                "exit_code": exit_code,
                "stdout": logs_stdout,
                "stderr": logs_stderr
            }
        except Exception as e:
            return {"status": "SYSTEM_FAULT", "error": str(e)}

    def evaluate_and_stage_mutation(self, agent_name: str, agent_code: str, block_text: str) -> str:
        """
        Parses emerging script logic, extracts its programmatic Birth Certificate, 
        and runs execution health validation in Docker before staging the code.
        """
        # 1. Parse critical Evolutionary constraints out of the raw response payload
        goal_match = re.search(r"GOAL:\s*(.*)", block_text, re.IGNORECASE)
        cost_match = re.search(r"COST:\s*(.*)", block_text, re.IGNORECASE)
        term_match = re.search(r"TERMINATION:\s*(.*)", block_text, re.IGNORECASE)
        
        if not (goal_match and cost_match and term_match):
            return "❌ [EVOLUTION REJECTED]: Code snippet missed vital Birth Certificate attributes (GOAL, COST, TERMINATION)."
            
        print(f"🧬 [EVOLUTION ENGINE]: Processing valid manifest criteria for target variant: '{agent_name}'")
        
        # 2. Write code to a temporary staging file for sandbox mounting
        staged_script_path = os.path.join(STAGED_AGENTS_DIR, agent_name)
        with open(staged_script_path, "w", encoding="utf-8") as f:
            f.write(agent_code)
        
        # 3. Execute script within isolated environment to catch fatal runtime crashes
        sandbox_res = self.run_in_sandbox(staged_script_path)
        
        if sandbox_res.get("status") != "COMPLETED":
            os.remove(staged_script_path) # Purge the failing code
            return f"❌ [EVOLUTION REJECTED]: Sandbox compile verification failure. Code crashed. Stderr: {sandbox_res.get('stderr').strip()}"
            
        # 4. If successful, generate the validation manifest
        manifest_path = staged_script_path + ".manifest"
        manifest_data = {
            "timestamp": datetime.now().isoformat(),
            "goal": goal_match.group(1).strip(),
            "cost": cost_match.group(1).strip(),
            "termination": term_match.group(1).strip(),
            "approved": False
        }
        
        with open(manifest_path, "w", encoding="utf-8") as fm:
            json.dump(manifest_data, fm, indent=4)
            
        return f"🟢 [MUTATION STAGED]: '{agent_name}' successfully passed sandbox inspection. Staged awaiting human review."

    def promote_staged_agent(self, agent_name: str) -> str:
        """
        Promotes a micro-agent from staging to the active production runtime directory.
        HARDENED DEFENSE LAYER: Requires manual human file signoff (.approved sidecar).
        """
        staged_script_path = os.path.join(STAGED_AGENTS_DIR, agent_name)
        manifest_path = staged_script_path + ".manifest"
        active_script_path = os.path.join(ACTIVE_AGENTS_DIR, agent_name)
        approval_token_path = staged_script_path + ".approved"
        
        if not os.path.exists(staged_script_path) or not os.path.exists(manifest_path):
            return f"❌ [PROMOTION FAULT]: Targeted mutation bundle '{agent_name}' does not exist in staging storage."
            
        # Hardened Verification: Enforce manual out-of-band file verification token
        if not os.path.exists(approval_token_path):
            return f"🔒 [PROMOTION ACCESS DENIED]: Self-modification execution blocked. Agent activation requires out-of-band operator manual authorization file placement (Create sidecar file: {agent_name}.approved)."
            
        with open(manifest_path, "r", encoding="utf-8") as fm:
            manifest = json.load(fm)
            
        # Transfer validated file to running operational profile
        shutil.copy2(staged_script_path, active_script_path)
        
        # Inject mutation records back to SQLite agent layout space
        try:
            import sqlite3
            DB_PATH = os.path.join(os.path.dirname(__file__), "swarm_core.db")
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO agents (name, instruction)
                VALUES (?, ?)
            """, (agent_name.replace(".py", ""), f"Self-evolved micro-node. Invariant constraint objective: {manifest.get('goal')}"))
            conn.commit()
            conn.close()
            
            # Clean up staging area after successful promotion
            os.remove(staged_script_path)
            os.remove(manifest_path)
            os.remove(approval_token_path)
            
        except Exception as e:
            print(f"⚠️ [RE-INDEX WARNING]: SQLite core update sequence aborted: {e}")
            
        return f"🚀 [PROMOTION SUCCESSFUL]: Micro-agent node '{agent_name}' activated into live rotation pool."

if __name__ == "__main__":
    hands = SwarmHands()
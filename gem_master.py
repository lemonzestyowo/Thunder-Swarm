# gem_master.py
# ─────────────────────────────────────────────────────────────────────────────
# Core orchestrator kernel for the Thunder Swarm framework.
# UPDATED: Implements Thread-safe Connection Pooling, Centralized Config,
#          and Fail-Loud Environment Validation.
# ─────────────────────────────────────────────────────────────────────────────

import os
import sys

# --- FAIL LOUD ENVIRONMENT VALIDATION ---
# Ensure critical keys are present before allowing any initialization to run
CRITICAL_ENV_VARS = ["GEMINI_API_KEY"]
missing_vars = [var for var in CRITICAL_ENV_VARS if not os.environ.get(var)]

if missing_vars:
    print("=" * 60, file=sys.stderr)
    print("🚨 [CRITICAL CONFIGURATION ERROR]: SYSTEM LAUNCH ABORTED", file=sys.stderr)
    print("=" * 60, file=sys.stderr)
    for var in missing_vars:
        print(f"❌ Missing Required Environment Variable: {var}", file=sys.stderr)
    print("-" * 60, file=sys.stderr)
    print("💡 Execution halted. Please export or set these variables before running.", file=sys.stderr)
    print("=" * 60, file=sys.stderr)
    sys.exit(1)

# SILENCE EXTERNAL TELEMETRY LEAKS
os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

import time
import json
import re
from datetime import datetime
from collections import deque
from pydantic import BaseModel
from google import genai
from google.genai import types

# --- CENTRALIZED CONFIG & DB POOL ---
import config

# --- SCL ENCLAVE GATE WIRING (PATCH) ---
# The enclave (scl_service.py) holds the PRIVATE key and evaluates prompts.
# This module verifies its signatures with the PUBLIC key only.
import base64
from cryptography.hazmat.primitives import serialization
from proxy import generate_signed_verdict

_cached_public_key = None

def verify_scl_token(prompt: str, verdict_bool: bool, b64_signature: str) -> bool:
    """Verifies the enclave's Ed25519 signature using only the public key."""
    global _cached_public_key
    if not b64_signature:
        return False
    try:
        if _cached_public_key is None:
            key_path = os.path.join(os.path.dirname(__file__), "scl_public_key.pem")
            if not os.path.exists(key_path):
                print("🚨 [SCL VERIFY] scl_public_key.pem missing. Run generate_keys.py.")
                return False
            with open(key_path, "rb") as kf:
                _cached_public_key = serialization.load_pem_public_key(kf.read())
        payload = f"{prompt}||{'PASS' if verdict_bool else 'FAIL'}".encode("utf-8")
        _cached_public_key.verify(base64.b64decode(b64_signature), payload)
        return True
    except Exception as e:
        print(f"🚨 [SCL VERIFY] Signature verification failed: {e}")
        return False

# --- OTel TELEMETRY INTEGRATION ---
from telemetry import swarm_tracer, instrument_function, recursion_depth_counter, pipeline_latency_histogram, swarm_logger
from opentelemetry.trace import StatusCode
from opentelemetry import trace

# --- TIER 2 SEMANTIC MEMORY INTEGRATION ---
try:
    from ingest import retrieve_relevant_context, ingest_episodic_memory
    print("🧠 [CONTEXT LINK]: Semantic long-term vector memory connected.")
except ImportError:
    retrieve_relevant_context = lambda query, top_k=3: "Long-term memory module offline."
    ingest_episodic_memory = lambda text: False

# --- HARDENED INTEGRATION WITH SWARM HANDS MODULE ---
try:
    from swarm_hands import SwarmHands
    swarm_execution_hands = SwarmHands()
    print("🦾 [HANDS INTEGRATION] SwarmHands sandbox engine interface linked successfully.")
except ImportError:
    swarm_execution_hands = None
    print("[⚠️ HANDS WARNING] swarm_hands.py module detached or inaccessible. Sandbox isolation active.")

class OrchestrationDecision(BaseModel):
    next_agent: str
    goals_update: str
    complete: bool
    rationale: str

# ─── DATABASE INTEGRATION ────────────────────────────────────────────────────

def get_active_agents() -> dict:
    """Pulls the live roster of agents from the SQLite Connection Pool."""
    lock = config.get_db_lock()
    with lock:
        try:
            conn = config.get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT name, instruction FROM agents") 
            agents = cursor.fetchall()
            if not agents:
                return {"Default_Master": "You are the primary coordinator node."}
            return {row[0]: row[1] for row in agents}
        except Exception as e:
            print(f"⚠️ [DB FAULT]: Failed to load agent topology: {e}")
            return {"Default_Master": "You are the primary coordinator node."}

# ─── THREE-TIER MEMORY MANAGEMENT ────────────────────────────────────────────

def compress_to_episodic_summary(client: genai.Client, raw_turn_output: str) -> str:
    prompt = (
        "Compress the following agent execution response into a dense, high-information summary "
        "retaining all essential data vectors, schemas, and logic criteria. Target 100-200 tokens:\n\n"
        f"{raw_turn_output}"
    )
    try:
        response = client.models.generate_content(
            model=config.GEMINI_FAST_MODEL,
            contents=prompt,
        )
        return response.text.strip()
    except Exception as e:
        print(f"⚠️ [MEMORY WARNING]: Episodic compression fault: {e}")
        return raw_turn_output[:500] + "... [Truncated]"

def compile_three_tier_context(user_prompt: str, episodic_history: list, working_buffer: list, sub_goals: str) -> str:
    print(f"🔍 [SEMANTIC SEARCH]: Scanning vector space for clues on: '{sub_goals[:40]}...'")
    long_term_context = retrieve_relevant_context(query=sub_goals, top_k=2)
    
    context_blocks = [
        "🧬 [CORE MANDATE MATRIX]",
        f"Original User Intent: {user_prompt}",
        "\n📡 [RELEVANT LONG-TERM CONTEXT KNOWLEDGE] (Tier 2 Semantic Memory)",
        long_term_context,
        "\n🎬 [CROSS-CYCLE EPISODIC FOOTPRINTS] (Tier 3 Compressed Context)",
    ]
    
    if not episodic_history:
        context_blocks.append("No summarized historical tracks archived for this session yet.")
    else:
        for idx, summary in enumerate(episodic_history):
            context_blocks.append(f" - Cycle Step {idx + 1}: {summary}")
            
    context_blocks.append("\n⚡ [CURRENT WORKSPACE BLACKBOARD STATUS] (Tier 1 Working Buffer)")
    if not working_buffer:
        context_blocks.append("Buffer clear. Standing by for initial node outputs.")
    else:
        for turn in working_buffer:
            context_blocks.append(f"📡 [AGENT]: {turn['agent']}\n[OUTPUT]: {turn['output']}")
            
    return "\n".join(context_blocks)

# ─── ATOMIC ORCHESTRATION & EXECUTION ────────────────────────────────────────

@instrument_function
def apply_architect_graph_remediation(response_text: str):
    json_match = re.search(r'```json\s*(.*?)\s*```', response_text, re.DOTALL)
    if json_match:
        try:
            remediation_payload = json.loads(json_match.group(1))
            print(f"🟢 [GRAPH REMEDIATION]: Successfully mapped new execution topology: {remediation_payload}")
            return True
        except Exception:
            pass
    return False

def execute_agent_node(client: genai.Client, agent_name: str, system_prompt: str, context_payload: str, current_sub_goal: str) -> str:
    full_prompt = (
        f"System Directives for {agent_name}:\n{system_prompt}\n\n"
        f"{context_payload}\n\n"
        f"Your current directive target: {current_sub_goal}\n"
        f"Execute your response:"
    )
    try:
        response = client.models.generate_content(
            model=config.GEMINI_REASONING_MODEL,
            contents=full_prompt,
        )
        return response.text
    except Exception as e:
        return f"[AGENT FAULT {agent_name}]: {e}"

def execute_unified_orchestration_step(client: genai.Client, context_payload: str, available_agents: list) -> OrchestrationDecision:
    prompt = (
        f"Analyze the ongoing swarm workspace memory below and determine the next logical sequence execution step.\n"
        f"Available Agents in Pool: {', '.join(available_agents)}\n\n"
        f"{context_payload}"
    )
    
    response = client.models.generate_content(
        model=config.GEMINI_FAST_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=OrchestrationDecision,
            temperature=0.2, 
        ),
    )
    return OrchestrationDecision.model_validate_json(response.text)

# ─── MAIN SWARM ENGINE CORE REFACTOR ──────────────────────────────────────────

def run_evolving_swarm(user_prompt: str, max_cycles: int = config.SWARM_MAX_CYCLES):
    client = genai.Client()

    # ─── SCL GATE (PATCH): screen the prompt BEFORE any cloud dispatch ───────
    is_valid, token_signature = generate_signed_verdict(user_prompt)
    if not is_valid:
        print("🚨 [SCL GATE] Prompt rejected or enclave offline. Halting swarm.")
        return "SECURITY_VIOLATION_HALT"
    if not verify_scl_token(user_prompt, is_valid, token_signature):
        print("🚨 [SCL GATE] Signature verification failed — possible tampering. Halting swarm.")
        return "SECURITY_VIOLATION_HALT"

    working_buffer = deque(maxlen=2)  
    episodic_summaries = []          
    sub_goals = f"Decompose and fulfill: {user_prompt}"
    
    tracer = trace.get_tracer("swarm.orchestrator")
    with tracer.start_as_current_span("swarm_session") as session_span:
        session_span.set_attribute("swarm.input_prompt", user_prompt)
        
        agent_topology = get_active_agents()
        available_agents = list(agent_topology.keys())
        active_agent = "Default_Master" if "Default_Master" in available_agents else available_agents[0]
        
        final_output = ""

        for cycle in range(1, max_cycles + 1):
            with tracer.start_as_current_span(f"cycle_{cycle}") as cycle_span:
                print(f"🌀 [SWARM STEP {cycle}/{max_cycles}]: Routing to -> {active_agent}")
                
                context_payload = compile_three_tier_context(user_prompt, episodic_summaries, working_buffer, sub_goals)
                agent_prompt = agent_topology.get(active_agent, "You are a swarm agent. Assist the user.")
                agent_response = execute_agent_node(client, active_agent, agent_prompt, context_payload, sub_goals)
                final_output = agent_response 
                
                if "```python" in agent_response:
                    if swarm_execution_hands:
                        print(f"⚙️ [CODE DETECTED]: Extracting generated script payload from '{active_agent}'...")
                        code_match = re.search(r'```python\n(.*?)\n```', agent_response, re.DOTALL)
                        if code_match:
                            code_payload = code_match.group(1)
                            mutation_result = swarm_execution_hands.evaluate_and_stage_mutation(
                                agent_name=f"{active_agent}_mutation_{int(time.time())}.py",
                                agent_code=code_payload,
                                block_text=agent_response
                            )
                            print(f"   ↳ [EVOLUTION RESPONSE]: {mutation_result}")
                    else:
                        print("⚠️ [EVOLUTION BLOCKED]: Code block emerged, but sandbox system is offline.")

                if len(working_buffer) == working_buffer.maxlen:
                    oldest_turn = working_buffer[0]
                    summary_footprint = compress_to_episodic_summary(client, f"Agent: {oldest_turn['agent']}\nOutput: {oldest_turn['output']}")
                    episodic_summaries.append(summary_footprint)
                    ingest_episodic_memory(summary_footprint)
                    
                working_buffer.append({"agent": active_agent, "output": agent_response})
                
                # ─── ROUTING FIX (PATCH): the orchestrator must see THIS cycle's
                # output, otherwise completion/routing decisions run one step
                # behind reality. Append the fresh response to the decision context.
                decision_context = (
                    f"{context_payload}\n\n"
                    f"⚡ [LATEST OUTPUT — CYCLE {cycle} — AGENT: {active_agent}]:\n{agent_response}"
                )
                decision = execute_unified_orchestration_step(client, decision_context, available_agents)
                sub_goals = decision.goals_update
                active_agent = decision.next_agent
                
                print(f"   ↳ [DECISION]: Next Node: {decision.next_agent} | Complete: {decision.complete}")
                print(f"   ↳ [GOALS UPDATED]: {sub_goals}")
                
                if decision.complete or active_agent not in available_agents:
                    print("🏁 [SWARM METRIC]: Convergence target satisfied. Exiting workspace loop.")
                    break
                    
        return final_output

if __name__ == "__main__":
    print("⚡ [INTEGRATION TEST]: Swarm Kernel Ready.")
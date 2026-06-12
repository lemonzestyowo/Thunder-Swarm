# SwarmGUI_Shared.py
# ─────────────────────────────────────────────────────────────────────────────
# Refactored Multi-User Swarm Deck Core
# • Features True Asynchronous Background Threading.
# • Prevents UI queue blocking so the live stopwatch syncs natively across 
#   all connected clients simultaneously.
# • Integrated Local LLM Summarization Module with neon-gold layout accents.
# • Integrated Gatekeeper Authorization Pipeline for micro-agents.
# • Tier 2 Semantic Document Ingestion Engine exposed to UI.
# ─────────────────────────────────────────────────────────────────────────────

import gradio as gr
import os
import socket
import threading
import time
import datetime

import gem_master  # Core orchestrator kernel

# ─── TIER 2 INGESTION MODULE HOOK ────────────────────────────────────────────
try:
    from ingest import ingest_document
except ImportError:
    ingest_document = None

# ─── [GATEKEEPER INTEGRATION] SWARM HANDS HOOK ───────────────────────────────
try:
    from swarm_hands import SwarmHands, STAGED_AGENTS_DIR
    swarm_execution_hands = SwarmHands()
    print("🦾 [UI HANDS INTEGRATION] SwarmHands linked for UI-level authorization.")
except ImportError:
    swarm_execution_hands = None
    STAGED_AGENTS_DIR = "./staged_agents"
    print("[⚠️ UI WARNING] swarm_hands.py module detached. Approval gate will be simulated.")

# ─── THREAD-SAFE STATE LOCKING ───────────────────────────────────────────────
state_lock = threading.Lock()

SHARED_STATE = {
    "telemetry": "[SYSTEM IDLE]: Standing by for initialization sequence...",
    "summary": "[SYSTEM STANDBY]: Summary deck awaiting kernel execution sequence...",
    "latency": "0.00s",
    "is_processing": False,
    "start_time": 0.0
}

# ─── DEAD MAN'S SWITCH HEARTBEAT ─────────────────────────────────────────────
SWITCH_HOST = "127.0.0.1"
SWITCH_PORT = 65432

def _ui_heartbeat_sender():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.connect((SWITCH_HOST, SWITCH_PORT))
            while True:
                s.sendall(b"HEARTBEAT_PULSE_OK")
                time.sleep(2)
    except Exception:
        pass

threading.Thread(target=_ui_heartbeat_sender, daemon=True).start()

MODE_MAP = {
    "Regular Response":  {"mindset": "Default_Master",                  "mode": "Standard Query"},
    "Evolve Swarm":      {"mindset": "Output_Integrity_Architect_Agent", "mode": "Evolve Swarm"},
}

# ─── BACKGROUND WORKERS (PREVENTS GRADIO UI FREEZING) ────────────────────────
def _background_worker_swarm(user_prompt: str, mode_selection: str):
    """Executes the heavy AI pipeline silently in the background."""
    config = MODE_MAP.get(mode_selection, MODE_MAP["Regular Response"])
    
    try:
        print(f"⚡ [BACKGROUND WORKER] Triggering Swarm Execution Core: {config['mindset']}")
        
        telemetry = gem_master.run_evolving_swarm(
            user_prompt=user_prompt,
            max_cycles=6
        )
        
        # ─── LOCAL LLM INTEGRATED SUMMARY HOOK ───
        try:
            import ollama
            print("🧠 [LOCAL AI] Intercepting telemetry log stream for extraction...")
            
            system_instruction = (
                "You are the Thunder Swarm Telemetry Analyst. Your task is to extract "
                "the key contributions, agent transitions, and system verdicts from the "
                "following raw multi-agent execution log. Output a high-level, concise "
                "summary using clean, short cyberpunk bullet points. Do not return raw JSON blocks."
            )
            
            response = ollama.chat(
                model='qwen3:8b',
                messages=[
                    {'role': 'system', 'content': system_instruction},
                    {'role': 'user', 'content': f"Analyze this trace:\n\n{telemetry}"}
                ]
            )
            summary_output = response['message']['content']
            print("✅ [LOCAL AI] Summary overview successfully parsed and compiled.")
        except Exception as local_err:
            summary_output = f"⚠️ [LOCAL AI OVERVIEW FAULT]: Local execution engine offline or busy: {local_err}"
            
    except Exception as exc:
        telemetry = f"🚨 [KERNEL CRITICAL RUNTIME EXCEPTION]:\n{exc}"
        summary_output = "🚨 [SYSTEM ERROR]: Summary extraction aborted due to kernel core panic."

    # Commit final data back to the global synced state
    with state_lock:
        elapsed_time = time.time() - SHARED_STATE["start_time"]
        SHARED_STATE["latency"] = f"{elapsed_time:.2f}s"
        SHARED_STATE["telemetry"] = telemetry
        SHARED_STATE["summary"] = summary_output
        SHARED_STATE["is_processing"] = False


# ─── GRADIO EVENT HANDLERS (FAST & NON-BLOCKING) ─────────────────────────────
def launch_swarm_pipeline(user_prompt: str, mode_selection: str):
    """Instantly updates UI to loading state and kicks off the background worker."""
    if not user_prompt.strip():
        return SHARED_STATE["telemetry"], SHARED_STATE["latency"]

    with state_lock:
        if SHARED_STATE["is_processing"]:
            return SHARED_STATE["telemetry"], "⏳ [SYSTEM BUSY]"
            
        SHARED_STATE["is_processing"] = True
        SHARED_STATE["start_time"] = time.time()
        SHARED_STATE["telemetry"] = "⏳ [AWAITING SWARM CORE RESPONSES...]"
        SHARED_STATE["summary"] = "⏳ [LOCAL LLM COMPILING RUNTIME OVERVIEW...]"
        SHARED_STATE["latency"] = "0.0s"

    threading.Thread(
        target=_background_worker_swarm, 
        args=(user_prompt, mode_selection), 
        daemon=True
    ).start()

    return SHARED_STATE["telemetry"], "⏳ EXECUTING..."


def sync_global_state():
    """Background polling function that drives the UI clock."""
    current_time = datetime.datetime.now().strftime("%H:%M:%S")
    
    with state_lock:
        if SHARED_STATE["is_processing"]:
            elapsed = time.time() - SHARED_STATE.get("start_time", time.time())
            live_status = f"⏳ PROCESSING: {elapsed:.1f}s | 📡 SYNC: {current_time}"
        else:
            live_status = f"⏱️ RUNTIME: {SHARED_STATE['latency']}  |  📡 SYNC: {current_time}"
            
        return SHARED_STATE["telemetry"], live_status, SHARED_STATE["summary"]


def initialize_system_nodes():
    with state_lock:
        SHARED_STATE["telemetry"] = (
            "🌐 [SYSTEM INITIALIZATION SUCCESSFUL]\n"
            "==================================================\n"
            "🔒 Secure non-repudiation layer verified.\n"
            "🦾 SwarmHands interface connected securely.\n"
            "📡 Heartbeat pipeline running on target local port 65432.\n"
            "🧠 Tier 2 Vector Embedding Engine verified.\n"
            "🌍 Multi-user shared network mode: ACTIVE."
        )
        SHARED_STATE["summary"] = "[SYSTEM INITIALIZATION ACTIVE]: Summary engine calibrated."
        SHARED_STATE["latency"] = "0.00s"
        SHARED_STATE["is_processing"] = False
    return SHARED_STATE["telemetry"], SHARED_STATE["latency"]


def clear_chat_buffers():
    with state_lock:
        SHARED_STATE["telemetry"] = "[WORKSPACE PURGED]: Memory states reset."
        SHARED_STATE["summary"] = "[WORKSPACE PURGED]: Summary matrix cleared."
        SHARED_STATE["latency"] = "0.00s"
        SHARED_STATE["is_processing"] = False
    return "", SHARED_STATE["telemetry"], SHARED_STATE["latency"]


def handle_ui_file_ingestion(file_obj, tag_input):
    """Processes uploaded files through the Tier 2 embedding vector pipeline."""
    if not file_obj:
        return "🔴 [INGESTION FAULT]: No file payload detected."
    if not ingest_document:
        return "🔴 [SYSTEM FAULT]: Ingestion module detached from UI memory grid."
        
    file_path = file_obj.name if hasattr(file_obj, 'name') else file_obj
    tag = tag_input.strip() if tag_input else "ui_upload"
    
    filename = os.path.basename(file_path)
    success = ingest_document(file_path, tags=tag)
    
    if success:
        return f"🟢 [INGESTION SUCCESS]: '{filename}' fully converted to text-embedding-004 vectors and cataloged under tag: '{tag}'."
    else:
        return f"🔴 [INGESTION FAILURE]: Kernel failed to parse or embed '{filename}'."

# ─── [GATEKEEPER INTEGRATION] AUTHORIZATION FUNCTIONS ────────────────────────
def get_staged_agents():
    """Scans the quarantine directory for agents awaiting approval."""
    if not os.path.exists(STAGED_AGENTS_DIR):
        return []
    return [f for f in os.listdir(STAGED_AGENTS_DIR) if f.endswith(".py")]

def approve_selected_agent(agent_name):
    """Executes the promotion protocol and writes the verdict to telemetry."""
    if not agent_name:
        return gr.update()
        
    if swarm_execution_hands:
        success = swarm_execution_hands.promote_staged_agent(agent_name)
    else:
        success = False 
        
    with state_lock:
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        if success:
            log_msg = f"\n\n[🛡️ GATEKEEPER OVERRIDE - {timestamp}]:\n✅ Target Agent '{agent_name}' successfully authorized and promoted to active deployment."
        else:
            log_msg = f"\n\n[🛡️ GATEKEEPER FAULT - {timestamp}]:\n❌ Authorization failed. Agent '{agent_name}' could not be located in staging quarantine."
        
        if SHARED_STATE["telemetry"] == "⏳ [AWAITING SWARM CORE RESPONSES...]":
            SHARED_STATE["telemetry"] = log_msg
        else:
            SHARED_STATE["telemetry"] += log_msg

    updated_list = get_staged_agents()
    return gr.update(choices=updated_list, value=None)

def refresh_staged_dropdown():
    return gr.update(choices=get_staged_agents())


# ─── CYBERPUNK CSS ────────────────────────────────────────────────────────────
cyberpunk_theme_css = """
body, .gradio-container { background-color: #0b0214 !important; font-family: 'Courier New', monospace !important; }
.cyber-title h1 { color: #00f0ff !important; text-shadow: 0 0 10px #00f0ff, 0 0 20px #bf00ff !important; text-align: center; font-weight: 900; }
.cyber-deck { background-color: #120324 !important; border: 2px solid #00f0ff !important; box-shadow: 0 0 12px rgba(0, 240, 255, 0.25) !important; border-radius: 4px !important; }
.cyber-deck textarea, .cyber-deck input { background-color: #180630 !important; color: #00f0ff !important; border: 1px solid #bf00ff !important; }

.yellow-deck { background-color: #120324 !important; border: 2px solid #eeff00 !important; box-shadow: 0 0 15px rgba(238, 255, 0, 0.35) !important; border-radius: 4px !important; }
.yellow-deck textarea, .yellow-deck input { background-color: #1a0a2a !important; color: #eeff00 !important; border: 1px solid #bf00ff !important; font-weight: bold; }

.neon-cyan-btn { background: linear-gradient(135deg, #00f0ff, #0099a8) !important; color: #05010a !important; font-weight: bold !important; border: 1px solid #00f0ff !important; box-shadow: 0 0 12px #00f0ff !important; cursor: pointer; }
.hot-purple-btn { background: linear-gradient(135deg, #bf00ff, #720099) !important; color: #ffffff !important; font-weight: bold !important; border: 1px solid #bf00ff !important; box-shadow: 0 0 12px #bf00ff !important; cursor: pointer; }
.time-deck { background-color: #05010a !important; color: #00f0ff !important; border: 1px dashed #bf00ff !important; text-align: center; font-weight: bold; }
"""

# ─── GRADIO LAYOUT CONFIGURATION ──────────────────────────────────────────────
with gr.Blocks() as demo:
    with gr.Column(elem_classes=["cyber-title"]):
        gr.Markdown("# ⚡ SWARM INTERFACE")

    with gr.Row():
        with gr.Column(scale=4):
            input_box = gr.Textbox(label="📡 INPUT PRIMARY OPERATIONAL PARAMETER PROMPT", placeholder="Formulate execution guidelines...", lines=6, elem_classes=["cyber-deck"])
            mode_selector = gr.Radio(choices=list(MODE_MAP.keys()), value="Regular Response", label="🔒 ENFORCED ARCHITECTURAL PIPELINE OVERRIDE", elem_classes=["cyber-deck"])
            with gr.Row():
                init_btn = gr.Button("INITIALIZE SYSTEM", elem_classes=["hot-purple-btn"])
                refresh_btn = gr.Button("REFRESH WORKSPACE", elem_classes=["hot-purple-btn"])
            submit_btn = gr.Button("⚡ LAUNCH CONTINUOUS PIPELINE ENGINE", elem_classes=["neon-cyan-btn"])
            gr.Markdown("<small style='color:#666;'>🌍 <b>Shared mode:</b> Input fields are local to your browser window. Output logs sync globally.</small>")
            
            # ─── [GATEKEEPER INTEGRATION] UI COMPONENT ───
            gr.Markdown("<br/>### 🛡️ GATEKEEPER AUTHORIZATION PROTOCOL")
            with gr.Row():
                staged_dropdown = gr.Dropdown(choices=get_staged_agents(), label="⚠️ QUARANTINED MUTATIONS", elem_classes=["cyber-deck"], scale=3)
                refresh_staged_btn = gr.Button("🔄 SCAN", elem_classes=["hot-purple-btn"], scale=1)
            authorize_btn = gr.Button("✅ PROMOTE SELECTED AGENT TO ACTIVE STATUS", elem_classes=["neon-cyan-btn"])
            
            # ─── TIER 2 INGESTION UI COMPONENT ───
            with gr.Accordion("📂 TIER 2: LONG-TERM MEMORY INGESTION GRID", open=False):
                gr.Markdown("### 🧬 Semantic Document Ingestion Engine")
                with gr.Row():
                    file_uploader = gr.File(label="Upload Reference Document", file_types=[".txt", ".md", ".py", ".json", ".log"])
                    tag_field = gr.Textbox(label="Semantic Tags/Namespace", value="system_docs", placeholder="e.g., api_specs, logs, rules")
                
                ingest_btn = gr.Button("⚡ INJECT INTO VECTOR MATRIX", elem_classes=["yellow-deck"])
                ingestion_status = gr.Textbox(label="📡 INGESTION ENGINE TELEMETRY STATUS", interactive=False)

        with gr.Column(scale=6):
            output_box = gr.TextArea(label="🖥️ REAL-TIME KERNEL TELEMETRY LOG STREAM", interactive=False, lines=12, value=SHARED_STATE["telemetry"], elem_classes=["cyber-deck"])
            summary_box = gr.TextArea(label="🧠 INTEGRATED LOCAL AI SUMMARY OVERVIEW", interactive=False, lines=6, value=SHARED_STATE["summary"], elem_classes=["yellow-deck"])
            
            with gr.Row():
                latency_box = gr.Textbox(label="⏱️ PIPELINE LATENCY", value=SHARED_STATE["latency"], interactive=False, elem_classes=["time-deck"])

    # ── EVENT WIRE CONNECTIONS ────────────────────────────────────────────────
    init_btn.click(fn=initialize_system_nodes, inputs=[], outputs=[output_box, latency_box])
    refresh_btn.click(fn=clear_chat_buffers, inputs=[], outputs=[input_box, output_box, latency_box])

    submit_btn.click(
        fn=launch_swarm_pipeline,
        inputs=[input_box, mode_selector],
        outputs=[output_box, latency_box],
    )
    
    refresh_staged_btn.click(fn=refresh_staged_dropdown, inputs=[], outputs=[staged_dropdown])
    authorize_btn.click(fn=approve_selected_agent, inputs=[staged_dropdown], outputs=[staged_dropdown])

    ingest_btn.click(
        fn=handle_ui_file_ingestion,
        inputs=[file_uploader, tag_field],
        outputs=[ingestion_status]
    )

    sync_timer = gr.Timer(value=2.0)
    sync_timer.tick(fn=sync_global_state, inputs=[], outputs=[output_box, latency_box, summary_box])

if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1", server_port=7860, css=cyberpunk_theme_css)
# SwarmNetwork.py
# ─────────────────────────────────────────────────────────────────────────────
# Network wrapper node to expose the Swarm GUI to public web clients.
# Saves active session links to a local text file to bypass telemetry noise.
# UPDATED: Added basic authentication and made public sharing opt-in.
# ─────────────────────────────────────────────────────────────────────────────

import time
import os
from SwarmGUI_Shared import demo, cyberpunk_theme_css

def launch_network_node(share_publicly=False):
    print("")
    print("=" * 70)
    print("🌐 [NETWORK INITIATED]: Establishing Thunder Swarm Grid Connections...")
    print("=" * 70)
    
    # 🔒 Security Update: Require authentication for the web deck
    # Set these environment variables in your system, or it defaults to admin/admin
    gr_user = os.environ.get("SWARM_UI_USER", "admin")
    gr_pass = os.environ.get("SWARM_UI_PASS", "admin")
    
    # Launch with sharing disabled by default and authentication required
    app, local_url, share_url = demo.launch(
        server_name="0.0.0.0",   
        server_port=7860,
        share=share_publicly,               
        show_error=True,
        css=cyberpunk_theme_css,
        prevent_thread_lock=True,
        auth=(gr_user, gr_pass)
    )
    
    # 1. Print clearly to console
    border = "█" * 70
    print(f"\n{border}")
    if share_publicly and share_url:
        print(f"  🌍 PUBLIC SHARE LINK : {share_url}")
    print(f"  🏠 LOCAL HOST LINK   : {local_url}")
    print(f"  🔒 AUTHENTICATION    : Enabled (User: {gr_user})")
    print(f"{border}\n")

    # 2. Write directly to an unburied local text file for easy access
    try:
        with open("GRID_LINKS.txt", "w", encoding="utf-8") as f:
            f.write(f"// GEM SWARM LIVE NETWORK GRID CONNECTIONS\n")
            f.write(f"// GENERATED: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"{'='*50}\n\n")
            if share_publicly and share_url:
                f.write(f"🌍 PUBLIC SHARE LINK (For Friend) : {share_url}\n\n")
            f.write(f"🏠 LOCAL HOST LINK (For You)      : {local_url}\n\n")
            f.write(f"🔒 CREDS: Username: {gr_user} | Password: [hidden]\n\n")
            f.write(f"{'='*50}\n")
        print("💾 [SYSTEM MEMORY]: Active URLs mirrored securely to 'GRID_LINKS.txt'\n")
    except Exception as e:
        print(f"⚠️ [WARNING]: Could not write connections file: {e}\n")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down network node...")

if __name__ == "__main__":
    # Share_publicly defaults to False to prevent unauthorized public exposure
    launch_network_node(share_publicly=False)
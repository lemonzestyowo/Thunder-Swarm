# proxy.py
# ─────────────────────────────────────────────────────────────────────────────
# SCL IPC Bridge.
# UPDATED: Stripped of all cryptographic access. Forwards evaluation requests 
# to the isolated SCL Enclave running on port 65433 to prevent forged signatures.
# ─────────────────────────────────────────────────────────────────────────────

import json
import socket

SCL_HOST = '127.0.0.1'
SCL_PORT = 65433

def generate_signed_verdict(user_prompt: str):
    """Bridges the prompt to the isolated SCL enclave for secure evaluation and signing."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(15.0)  # Timebox the Ollama response window
            s.connect((SCL_HOST, SCL_PORT))
            
            # Pack and send the payload
            payload = json.dumps({"prompt": user_prompt}) + "\n"
            s.sendall(payload.encode('utf-8'))
            
            # Await the cryptographically signed response
            response_data = b""
            while True:
                chunk = s.recv(4096)
                if not chunk:
                    break
                response_data += chunk
                if b"\n" in response_data:
                    break
                    
            response_json = json.loads(response_data.decode('utf-8').strip())
            return response_json.get("valid", False), response_json.get("signature")
            
    except ConnectionRefusedError:
        print("\n🚨 [PROXY FAULT]: SCL Enclave is offline. Start 'scl_service.py' in a separate process.")
        return False, None
    except Exception as e:
        print(f"\n⚠️ [PROXY COMMUNICATION FAULT]: {e}")
        return False, None
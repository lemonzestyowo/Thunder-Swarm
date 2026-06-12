# generate_keys.py
import os
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

def main():
    print("🔒 Generating secure cryptographic key-pair for SCL validation...")
    private_key = ed25519.Ed25519PrivateKey.generate()
    
    # Define paths: Keep public key in repo, but hide private key in the user profile directory
    project_root = os.path.dirname(os.path.abspath(__file__))
    user_profile = os.environ.get("USERPROFILE", project_root) 
    
    private_key_path = os.path.join(user_profile, ".thunder_scl_private_key.pem")
    public_key_path = os.path.join(project_root, "scl_public_key.pem")
    
    # Export Private Key securely to the user profile
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    with open(private_key_path, "wb") as f:
        f.write(private_pem)
    
    # Export Public Key inside the project repository
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )
    with open(public_key_path, "wb") as f:
        f.write(public_pem)
        
    print("✅ Complete.")
    print(f"       Public Key (Safe to keep in project): {public_key_path}")
    print(f"🔒 ISOLATED Private Key (Saved to User Profile): {private_key_path}")

if __name__ == "__main__":
    main()
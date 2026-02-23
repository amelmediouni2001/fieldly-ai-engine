#!/usr/bin/env python3
"""
Helper script to get JWT token for incident logging.
Run this once, copy the token, and set it as environment variable.
"""

import requests
import sys

API_BASE = "http://192.168.1.12:3000"

def get_token(email: str, password: str) -> str:
    """Login and get JWT token."""
    try:
        resp = requests.post(
            f"{API_BASE}/api/auth/login",
            json={"email": email, "password": password},
            timeout=10
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get('accessToken', '')
    except requests.RequestException as exc:
        print(f"❌ Login failed: {exc}")
        sys.exit(1)

if __name__ == "__main__":
    print("╔══════════════════════════════════════╗")
    print("║   Get JWT Token for PIM Brain        ║")
    print("╚══════════════════════════════════════╝\n")
    
    email = input("Enter your email: ").strip()
    password = input("Enter your password: ").strip()
    
    print("\nLogging in...")
    token = get_token(email, password)
    
    if token:
        print("\n✅ SUCCESS! Copy this token:\n")
        print(f"export PIM_JWT_TOKEN=\"{token}\"\n")
        print("Or add to your .zshrc/.bashrc:\n")
        print(f'echo \'export PIM_JWT_TOKEN="{token}"\' >> ~/.zshrc\n')
        print("Then run the face recognition engine:")
        print("source ~/.zshrc && python face_recognition_engine.py")
    else:
        print("\n❌ Failed to get token")

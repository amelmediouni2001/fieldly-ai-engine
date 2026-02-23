#!/usr/bin/env python3
"""
Simple test to manually log an incident to the backend
"""
import os
import requests

API_BASE = "http://192.168.1.12:3000"
INCIDENT_ENDPOINT = f"{API_BASE}/api/security/incidents"
TOKEN_FILE = os.path.expanduser("~/.pim_jwt_token")

def get_token():
    """Read JWT token from file"""
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, 'r') as f:
            token = f.read().strip()
            return token if token else None
    return None

def test_incident():
    token = get_token()
    if not token:
        print("❌ No JWT token. Login in Flutter app first.")
        return
    
    print(f"✓ Token loaded: {token[:20]}...")
    
    # Create a simple test image
    try:
        import cv2
        import numpy as np
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        frame[:, :] = (0, 0, 255)  # Red frame
        _, buffer = cv2.imencode('.jpg', frame)
        
        files = {'image': ('test.jpg', buffer.tobytes(), 'image/jpeg')}
        data = {'type': 'intruder'}
        headers = {'Authorization': f'Bearer {token}'}
        
        print(f"Posting to: {INCIDENT_ENDPOINT}")
        resp = requests.post(INCIDENT_ENDPOINT, files=files, data=data, headers=headers, timeout=10)
        
        print(f"Status: {resp.status_code}")
        print(f"Response: {resp.text[:200]}")
        
        if resp.status_code in [200, 201]:
            print("✅ SUCCESS! Check Flutter app Incident History.")
        else:
            print(f"❌ Failed with status {resp.status_code}")
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    test_incident()

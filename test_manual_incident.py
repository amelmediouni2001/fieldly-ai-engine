#!/usr/bin/env python3
"""
Manual incident logging test - bypasses AI detection
"""
import os
import sys
import requests
import cv2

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

def log_test_incident(incident_type: str):
    """Create a solid color test image and log as incident"""
    token = get_token()
    if not token:
        print("❌ No JWT token found. Run the app first to login.")
        return False
    
    # Create a test frame (red color)
    test_frame = 255 * (([0, 0, 1]) if incident_type == 'intruder' else ([0, 1, 0]))
    test_frame = (test_frame * 100).astype('uint8')
    frame = cv2.resize(cv2.cvtColor(cv2.imread(__file__) or 
            cv2.Mat.zeros((480, 640, 3), cv2.CV_8UC3), cv2.COLOR_BGR2RGB), (640, 480))
    # Simple red frame
    frame = 255 * ([0, 0, 1]) if incident_type == 'intruder' else 255 * ([0, 1, 0])
    frame = (frame.reshape(1, 1, 3) * 100).astype('uint8')
    frame = cv2.resize(frame, (640, 480))
    
    _, buffer = cv2.imencode('.jpg', frame)
    
    files = {'image': ('test.jpg', buffer.tobytes(), 'image/jpeg')}
    data = {'type': incident_type}
    headers = {'Authorization': f'Bearer {token}'}
    
    try:
        resp = requests.post(
            INCIDENT_ENDPOINT,
            files=files,
            data=data,
            headers=headers,
            timeout=10
        )
        resp.raise_for_status()
        print(f"✅ {incident_type.upper()} logged successfully!")
        return True
    except Exception as e:
        print(f"❌ Failed: {e}")
        return False

if __name__ == "__main__":
    incident_type = sys.argv[1] if len(sys.argv) > 1 else "intruder"
    log_test_incident(incident_type)

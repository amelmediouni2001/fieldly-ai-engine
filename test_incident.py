#!/usr/bin/env python3
"""
Test script to create a test incident and verify the endpoint works.
"""

import requests
import cv2
import numpy as np
import sys

API_BASE = "http://192.168.1.12:3000"

def login(email: str, password: str) -> str:
    """Get JWT token."""
    resp = requests.post(
        f"{API_BASE}/api/auth/login",
        json={"email": email, "password": password}
    )
    resp.raise_for_status()
    return resp.json()['accessToken']

def create_test_incident(token: str, incident_type: str = 'intruder'):
    """Create a test incident with a generated image."""
    # Create a simple test image (100x100 red square)
    img = np.zeros((100, 100, 3), dtype=np.uint8)
    img[:, :] = (0, 0, 255)  # Red in BGR
    
    # Add text
    cv2.putText(img, "TEST", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    
    # Encode to JPEG
    _, buffer = cv2.imencode('.jpg', img)
    
    # Send request
    files = {'image': ('test.jpg', buffer.tobytes(), 'image/jpeg')}
    data = {'type': incident_type}
    headers = {'Authorization': f'Bearer {token}'}
    
    print(f"Creating {incident_type} incident...")
    resp = requests.post(
        f"{API_BASE}/api/security/incidents",
        files=files,
        data=data,
        headers=headers
    )
    
    print(f"Status: {resp.status_code}")
    print(f"Response: {resp.text}")
    
    if resp.status_code == 201:
        print("✅ Incident created successfully!")
        return resp.json()
    else:
        print("❌ Failed to create incident")
        return None

def get_incidents(token: str):
    """Fetch all incidents."""
    headers = {'Authorization': f'Bearer {token}'}
    resp = requests.get(f"{API_BASE}/api/security/incidents", headers=headers)
    resp.raise_for_status()
    return resp.json()

if __name__ == "__main__":
    print("╔══════════════════════════════════════╗")
    print("║   Test Incident Creation             ║")
    print("╚══════════════════════════════════════╝\n")
    
    email = input("Email: ").strip()
    password = input("Password: ").strip()
    
    print("\n1. Logging in...")
    try:
        token = login(email, password)
        print("✅ Login successful\n")
    except Exception as e:
        print(f"❌ Login failed: {e}")
        sys.exit(1)
    
    print("2. Creating test INTRUDER incident...")
    incident1 = create_test_incident(token, 'intruder')
    
    print("\n3. Creating test ANIMAL incident...")
    incident2 = create_test_incident(token, 'animal')
    
    print("\n4. Fetching all incidents...")
    incidents = get_incidents(token)
    print(f"✅ Found {len(incidents)} incident(s)\n")
    
    for i, inc in enumerate(incidents, 1):
        print(f"{i}. {inc['type'].upper()} - {inc['timestamp']}")
    
    print("\n✅ Test complete! Check your Flutter app now.")

"""
PIM Brain – Real-time face recognition for the Fieldly security whitelist.

Workflow
--------
1. Pull the authorised staff list + photos from the NestJS backend.
2. Encode every face with `face_recognition`.
3. Open the PC webcam via OpenCV and match each frame against
   the known encodings.
4. Recognised → green box + name.  Unknown → red box + "INTRUDER".
5. Detect animals using Haar Cascade (cat/dog detection).
"""

import sys
import os
import time
import tempfile
from typing import Optional, List, Dict
from dotenv import load_dotenv

load_dotenv()  # loads .env from the same directory automatically

os.environ["PYTHONUNBUFFERED"] = "1"

import requests
import cv2
import numpy as np
import face_recognition

# ── Configuration ────────────────────────────────────────────
API_BASE = os.getenv("PIM_API_URL", "http://192.168.1.12:3000")  # Updated to WiFi IP
SYNC_ENDPOINT = f"{API_BASE}/api/security/sync"
INCIDENT_ENDPOINT = f"{API_BASE}/api/security/incidents"
AUTH_ENDPOINT = f"{API_BASE}/api/auth/signin"
CAMERA_INDEX = int(os.getenv("PIM_CAMERA", "0"))       # 0 = default webcam
FRAME_SCALE = 0.25          # down-scale for faster recognition
MATCH_TOLERANCE = 0.5       # lower = stricter matching (default 0.6)
REFRESH_INTERVAL = 60       # re-sync staff list every N seconds
ENABLE_ANIMAL_DETECTION = True  # Enable animal detection
ENABLE_INCIDENT_LOGGING = True  # Enable automatic incident logging
INCIDENT_COOLDOWN = 10      # Seconds between logging same type of incident

# Credentials for AI engine login (FALLBACK ONLY)
# Primary method: login in the Flutter app → token is auto-saved to ~/.pim_jwt_token
# These credentials are only used if no token file exists (e.g. first run before app login)
AI_EMAIL = os.getenv("PIM_AI_EMAIL", "")   # fallback email
AI_PASSWORD = os.getenv("PIM_AI_PASSWORD", "")  # fallback password

# Token file location — written by the backend when a user logs in via Flutter
TOKEN_FILE = os.path.expanduser("~/.pim_jwt_token")

# JWT token (auto-loaded from token file or credentials)
JWT_TOKEN = os.getenv("PIM_JWT_TOKEN", "")

# Profile endpoint to check who the token belongs to
PROFILE_ENDPOINT = f"{API_BASE}/api/user/profile"


# ── Helpers ──────────────────────────────────────────────────

def get_jwt_token() -> Optional[str]:
    """Auto-login to backend and get JWT token."""
    global JWT_TOKEN
    
    if JWT_TOKEN:
        print("[AUTH] Using provided JWT token")
        return JWT_TOKEN
    
    # Try to read token from file (shared with app)
    if os.path.exists(TOKEN_FILE):
        try:
            with open(TOKEN_FILE, 'r') as f:
                token = f.read().strip()
                if token:
                    print("[AUTH] ✓ Token loaded from app cache")
                    return token
        except Exception as e:
            print(f"[WARN] Could not read token file: {e}")
    
    # If no token file, try to login with credentials
    print("[AUTH] No token file found. Attempting to auto-login...")
    if not AI_EMAIL or not AI_PASSWORD:
        return None
    
    try:
        resp = requests.post(
            AUTH_ENDPOINT,
            json={"identifier": AI_EMAIL, "password": AI_PASSWORD},
            timeout=10
        )
        resp.raise_for_status()
        data = resp.json()
        JWT_TOKEN = data.get("accessToken")
        if JWT_TOKEN:
            # Save token to file for future use
            try:
                with open(TOKEN_FILE, 'w') as f:
                    f.write(JWT_TOKEN)
                print("[AUTH] ✓ Auto-login successful! Token saved.")
            except Exception as e:
                print(f"[WARN] Could not save token file: {e}")
            return JWT_TOKEN
        else:
            print("[ERROR] Backend returned no token")
            return None
    except requests.RequestException as exc:
        print(f"[ERROR] Auto-login failed: {exc}")
        return None


def identify_user(token: str) -> Optional[str]:
    """Call /api/user/profile to find out which user this token belongs to."""
    try:
        resp = requests.get(
            PROFILE_ENDPOINT,
            headers={'Authorization': f'Bearer {token}'},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        name = data.get('name', '')
        email = data.get('email', '')
        farm = data.get('farmName', '')
        return f"{name} ({email}) – farm: {farm}"
    except Exception:
        return None


def fetch_staff_list() -> List[Dict]:
    """Pull the whitelist from the backend (filtered by logged-in user)."""
    token = JWT_TOKEN or get_jwt_token()
    if not token:
        print("[WARN] No JWT token – cannot fetch staff list.")
        return []
    try:
        headers = {'Authorization': f'Bearer {token}'}
        resp = requests.get(SYNC_ENDPOINT, headers=headers, timeout=10)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as exc:
        print(f"[WARN] Could not reach backend: {exc}")
        return []


def download_image(image_path: str) -> Optional[np.ndarray]:
    """Download a staff photo and return it as an RGB numpy array."""
    url = f"{API_BASE}{image_path}"
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        # Decode image bytes → numpy array
        arr = np.frombuffer(resp.content, dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if bgr is None:
            return None
        return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    except requests.RequestException:
        return None


def save_incident(frame: np.ndarray, incident_type: str) -> bool:
    """Save incident to backend with captured frame."""
    global JWT_TOKEN
    
    token = JWT_TOKEN or get_jwt_token()
    
    if not token:
        print("[WARN] No JWT token available. Cannot save incident.")
        return False
    
    try:
        # Convert frame to JPEG
        _, buffer = cv2.imencode('.jpg', frame)
        
        # Create multipart request
        files = {'image': ('incident.jpg', buffer.tobytes(), 'image/jpeg')}
        data = {'type': incident_type}
        headers = {'Authorization': f'Bearer {token}'}
        
        resp = requests.post(
            INCIDENT_ENDPOINT,
            files=files,
            data=data,
            headers=headers,
            timeout=10
        )
        resp.raise_for_status()
        print(f"[INCIDENT] {incident_type.upper()} logged to database")
        return True
    except requests.RequestException as exc:
        # If 401 (token expired), try to get a fresh token and retry once
        if "401" in str(exc):
            print("[WARN] Token expired (401). Getting fresh token...")
            JWT_TOKEN = None  # Clear invalid token
            
            # Delete token file to force re-login
            if os.path.exists(TOKEN_FILE):
                try:
                    os.remove(TOKEN_FILE)
                except:
                    pass
            
            # Try to get fresh token via credentials
            new_token = get_jwt_token()
            if new_token and new_token != token:
                print("[AUTH] Got fresh token. Retrying incident upload...")
                JWT_TOKEN = new_token
                # Retry once with new token
                try:
                    headers = {'Authorization': f'Bearer {new_token}'}
                    resp = requests.post(
                        INCIDENT_ENDPOINT,
                        files=files,
                        data=data,
                        headers=headers,
                        timeout=10
                    )
                    resp.raise_for_status()
                    print(f"[INCIDENT] {incident_type.upper()} logged to database (retry)")
                    return True
                except requests.RequestException as exc2:
                    print(f"[ERROR] Retry failed: {exc2}")
                    return False
        
        print(f"[ERROR] Failed to log incident: {exc}")
        return False


def build_encodings(staff: list[dict]):
    """
    For each staff member, download the photo and compute the 128-d face
    encoding.  Returns parallel lists of (encodings, names).
    """
    known_encodings: list[np.ndarray] = []
    known_names: list[str] = []

    for member in staff:
        name = member.get("name", "Unknown")
        image_path = member.get("imagePath", "")
        if not image_path:
            continue

        print(f"  ↳ Encoding face for: {name} …", end=" ")
        img = download_image(image_path)
        if img is None:
            print("SKIP (download failed)")
            continue

        faces = face_recognition.face_encodings(img)
        if not faces:
            print("SKIP (no face detected)")
            continue

        known_encodings.append(faces[0])
        known_names.append(name)
        print("OK ✓")

    return known_encodings, known_names


# MobileNet SSD classes (index → label)
SSD_CLASSES = [
    "background", "aeroplane", "bicycle", "bird", "boat",
    "bottle", "bus", "car", "cat", "chair",
    "cow", "diningtable", "dog", "horse", "motorbike",
    "person", "pottedplant", "sheep", "sofa", "train", "tvmonitor",
]

# Indices of animal classes inside SSD_CLASSES
ANIMAL_CLASS_IDS = {3, 8, 10, 12, 13, 17}  # bird, cat, cow, dog, horse, sheep
PERSON_CLASS_ID = 15

# DNN confidence threshold for detections
SSD_CONFIDENCE = 0.45

# Path to downloaded model files
MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")


def load_animal_detector():
    """Load MobileNet SSD deep-learning model for multi-class object detection."""
    prototxt = os.path.join(MODEL_DIR, "MobileNetSSD_deploy.prototxt")
    caffemodel = os.path.join(MODEL_DIR, "MobileNetSSD_deploy.caffemodel")

    if not os.path.exists(prototxt) or not os.path.exists(caffemodel):
        print("  ✗ MobileNet SSD model files not found in ./models/")
        print("    Expected: MobileNetSSD_deploy.prototxt + .caffemodel")
        return None

    net = cv2.dnn.readNetFromCaffe(prototxt, caffemodel)
    print("  ✓ MobileNet SSD loaded (detects: bird, cat, cow, dog, horse, sheep)")
    return net


def iou(boxA, boxB):
    """Compute Intersection-over-Union between two (left,top,right,bottom) boxes."""
    xA = max(boxA[0], boxB[0])
    yA = max(boxA[1], boxB[1])
    xB = min(boxA[2], boxB[2])
    yB = min(boxA[3], boxB[3])
    inter = max(0, xB - xA) * max(0, yB - yA)
    if inter == 0:
        return 0.0
    areaA = (boxA[2] - boxA[0]) * (boxA[3] - boxA[1])
    areaB = (boxB[2] - boxB[0]) * (boxB[3] - boxB[1])
    return inter / float(areaA + areaB - inter)


def detect_animals(frame, net, face_boxes):
    """Detect animals using MobileNet SSD, filtering out regions that overlap with known human faces."""
    if net is None:
        return []

    h, w = frame.shape[:2]
    blob = cv2.dnn.blobFromImage(
        cv2.resize(frame, (300, 300)), 0.007843, (300, 300), 127.5
    )
    net.setInput(blob)
    raw_detections = net.forward()

    animals = []
    for i in range(raw_detections.shape[2]):
        class_id = int(raw_detections[0, 0, i, 1])
        confidence = raw_detections[0, 0, i, 2]

        if confidence < SSD_CONFIDENCE:
            continue

        # Only keep animal classes (skip person and everything else)
        if class_id not in ANIMAL_CLASS_IDS:
            continue

        # Scale bounding box back to original frame
        left   = int(raw_detections[0, 0, i, 3] * w)
        top    = int(raw_detections[0, 0, i, 4] * h)
        right  = int(raw_detections[0, 0, i, 5] * w)
        bottom = int(raw_detections[0, 0, i, 6] * h)
        animal_box = (left, top, right, bottom)

        # Skip if this box overlaps significantly with any human face
        overlaps_face = False
        for fb in face_boxes:
            if iou(animal_box, fb) > 0.3:
                overlaps_face = True
                break
        if overlaps_face:
            continue

        label = SSD_CLASSES[class_id] if class_id < len(SSD_CLASSES) else "animal"
        animals.append({
            'type': label.upper(),
            'bbox': animal_box,
            'confidence': float(confidence),
        })

    return animals


# ── Main loop ────────────────────────────────────────────────

def main():
    print("╔══════════════════════════════════════╗")
    print("║   PIM Brain – Security Watchdog 🐕   ║")
    print("╚══════════════════════════════════════╝")
    print()

    # --- Initial sync ---
    print("[1/3] Fetching staff whitelist …")
    staff = fetch_staff_list()
    if not staff:
        print("  ⚠  No staff found – everyone will be flagged as INTRUDER.")
    else:
        print(f"  ✓ {len(staff)} staff member(s) received.")

    print("[2/3] Building face encodings …")
    known_encodings, known_names = build_encodings(staff)
    print(f"  ✓ {len(known_encodings)} face(s) encoded.\n")

    # --- Load animal detector (DNN) ---
    animal_net = None
    if ENABLE_ANIMAL_DETECTION:
        print("[2.5/3] Loading animal detector (MobileNet SSD) …")
        animal_net = load_animal_detector()
        if animal_net is None:
            print("  ⚠ Animal detection disabled (model not found)")
        print()

    # --- Open webcam ---
    print(f"[3/3] Opening webcam (index {CAMERA_INDEX}) …")
    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        print("  ✗ Cannot open webcam. Exiting.")
        sys.exit(1)
    print("  ✓ Webcam ready.  Press 'q' to quit.\n")

    last_sync = time.time()
    last_intruder_log = 0
    last_animal_log = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[ERR] Failed to grab frame.")
            break

        # --- Periodic re-sync ---
        if time.time() - last_sync > REFRESH_INTERVAL:
            print("[SYNC] Refreshing staff list …")
            staff = fetch_staff_list()
            known_encodings, known_names = build_encodings(staff)
            last_sync = time.time()

        # --- Detect & recognise ---
        small = cv2.resize(frame, (0, 0), fx=FRAME_SCALE, fy=FRAME_SCALE)
        rgb_small = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)

        face_locations = face_recognition.face_locations(rgb_small)
        face_encs = face_recognition.face_encodings(rgb_small, face_locations)

        # --- Collect human face bounding boxes (full-scale) for overlap filtering ---
        human_face_boxes = []
        for (top_f, right_f, bottom_f, left_f) in face_locations:
            human_face_boxes.append((
                int(left_f   / FRAME_SCALE),
                int(top_f    / FRAME_SCALE),
                int(right_f  / FRAME_SCALE),
                int(bottom_f / FRAME_SCALE),
            ))

        # --- Detect animals (DNN, filtered against face regions) ---
        animals_detected = []
        if ENABLE_ANIMAL_DETECTION and animal_net is not None:
            animals_detected = detect_animals(frame, animal_net, human_face_boxes)

        # --- Draw animal detections first (so they appear behind human faces) ---
        for animal in animals_detected:
            left, top, right, bottom = animal['bbox']
            animal_type = animal['type']
            
            # Yellow box for animals
            color = (0, 255, 255)  # Yellow in BGR
            
            cv2.rectangle(frame, (left, top), (right, bottom), color, 3)
            
            label_h = 45
            cv2.rectangle(
                frame,
                (left, bottom),
                (right, bottom + label_h),
                color,
                cv2.FILLED,
            )
            
            conf_pct = int(animal.get('confidence', 0) * 100)
            cv2.putText(
                frame,
                f"{animal_type} {conf_pct}%",
                (left + 8, bottom + 32),
                cv2.FONT_HERSHEY_DUPLEX,
                1.1,
                (0, 0, 0),  # Black text on yellow
                2,
            )

        # --- Process human faces ---
        intruder_detected = False
        for encoding, (top, right, bottom, left) in zip(face_encs, face_locations):
            # Scale back to original frame size
            top    = int(top    / FRAME_SCALE)
            right  = int(right  / FRAME_SCALE)
            bottom = int(bottom / FRAME_SCALE)
            left   = int(left   / FRAME_SCALE)

            name = "INTRUDER"
            color = (0, 0, 255)  # red

            if known_encodings:
                distances = face_recognition.face_distance(known_encodings, encoding)
                best_idx = int(np.argmin(distances))
                if distances[best_idx] <= MATCH_TOLERANCE:
                    name = known_names[best_idx]
                    color = (0, 255, 0)  # green
                else:
                    intruder_detected = True
            else:
                intruder_detected = True

            # Draw bounding box (thicker for visibility)
            cv2.rectangle(frame, (left, top), (right, bottom), color, 3)

            # Draw label background (taller for larger text)
            label_h = 45
            cv2.rectangle(
                frame,
                (left, bottom),
                (right, bottom + label_h),
                color,
                cv2.FILLED,
            )

            # Draw name text (larger, bolder)
            cv2.putText(
                frame,
                name,
                (left + 8, bottom + 32),
                cv2.FONT_HERSHEY_DUPLEX,
                1.1,  # Increased font size
                (255, 255, 255),
                2,    # Increased thickness
            )
        
        # --- Log incidents to database ---
        current_time = time.time()
        
        # Log intruder if detected and cooldown passed
        if ENABLE_INCIDENT_LOGGING and intruder_detected:
            if current_time - last_intruder_log > INCIDENT_COOLDOWN:
                if save_incident(frame, 'intruder'):
                    last_intruder_log = current_time
        
        # Log animal if detected and cooldown passed
        if ENABLE_INCIDENT_LOGGING and animals_detected:
            if current_time - last_animal_log > INCIDENT_COOLDOWN:
                if save_incident(frame, 'animal'):
                    last_animal_log = current_time

        cv2.imshow("PIM Brain – Security Feed", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()
    print("\n[EXIT] PIM Brain stopped.")


if __name__ == "__main__":
    print("\n" + "="*60)
    print("🎯 PIM Security - AI Face Recognition Engine")
    print("="*60)
    
    # Auto-get JWT token if not provided
    if not JWT_TOKEN:
        print("\n[STARTUP] Checking for JWT token...")
        print(f"[STARTUP] Token file: {TOKEN_FILE}")
        
        token = get_jwt_token()
        if token:
            JWT_TOKEN = token
        else:
            print("\n[ERROR] Could not get JWT token!")
            print("\nTo fix this:")
            print("  1. Open the Flutter app and LOG IN → token is auto-saved")
            print("  2. Then run this AI engine again")
            print("  (Fallback: set PIM_AI_EMAIL + PIM_AI_PASSWORD in .env)")
            sys.exit(1)
    
    # Show which user the AI is monitoring
    user_info = identify_user(JWT_TOKEN)
    if user_info:
        print(f"\n[STARTUP] 🛡️  Monitoring: {user_info}")
        print("[STARTUP]    To switch farms, log in with a different account in the app.")
    else:
        print("\n[STARTUP] ⚠  Could not identify user (token may be expired).")
        print("[STARTUP]    Please re-login in the Flutter app.")
    print("\n[STARTUP] Starting face recognition engine...")
    main()


#hello its just me testing something so i can push
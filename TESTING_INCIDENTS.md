# Testing Incident History

## Setup (One-time)

### 1. Get Your JWT Token

```bash
cd /Users/macbook/Desktop/pim/face_recognition_ai
python get_token.py
```

Enter your email/password, then **copy the export command** it shows.

### 2. Set the Token

```bash
# Temporary (for this session only):
export PIM_JWT_TOKEN="your-token-here"

# OR Permanent (add to ~/.zshrc):
echo 'export PIM_JWT_TOKEN="your-token-here"' >> ~/.zshrc
source ~/.zshrc
```

## Testing Incident Logging

### Method 1: Automatic (AI Engine) ✨

1. **Start the backend:**
   ```bash
   cd /Users/macbook/Desktop/pim/PIM_BACKEND
   npm run start:dev
   ```

2. **Run the AI engine with token:**
   ```bash
   cd /Users/macbook/Desktop/pim/face_recognition_ai
   export PIM_JWT_TOKEN="your-token"
   ./venv/bin/python face_recognition_engine.py
   ```

3. **Trigger incidents:**
   - Show your face (if not in whitelist) → **Intruder logged every 10 seconds**
   - Show your cat/dog → **Animal logged every 10 seconds**
   - Check console for: `[INCIDENT] INTRUDER logged to database`

4. **Check your Flutter app:**
   - Open drawer → "Incident History"
   - Pull to refresh
   - See your logged incidents with timestamps!

### Method 2: Manual API Test (cURL)

```bash
# Get token
TOKEN=$(curl -s -X POST http://192.168.1.12:3000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"your-email","password":"your-pass"}' \
  | python3 -c "import sys, json; print(json.load(sys.stdin)['accessToken'])")

# Create incident with any test image
curl -X POST http://192.168.1.12:3000/api/security/incidents \
  -H "Authorization: Bearer $TOKEN" \
  -F "type=animal" \
  -F "image=@/path/to/cat-photo.jpg"
```

## Configuration

Edit `face_recognition_engine.py`:

```python
ENABLE_INCIDENT_LOGGING = True   # Enable/disable logging
INCIDENT_COOLDOWN = 10          # Seconds between same type logs
API_BASE = "http://192.168.1.12:3000"  # Your backend URL
```

## Troubleshooting

### "No JWT token set" warning
- Run `get_token.py` and export the token
- Check: `echo $PIM_JWT_TOKEN` should show your token

### Incidents not appearing in app
1. Check backend is running on port 3000
2. Verify token is valid: `curl -H "Authorization: Bearer $PIM_JWT_TOKEN" http://192.168.1.12:3000/api/security/incidents`
3. Check backend logs for errors
4. Pull to refresh in the app

### "Failed to log incident" error
- Backend URL wrong (check API_BASE in config)
- Token expired (get new token)
- Network issue (ping 192.168.1.12)

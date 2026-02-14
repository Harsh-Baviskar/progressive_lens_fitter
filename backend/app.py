from flask import Flask, request, jsonify
import cv2
import mediapipe as mp
import numpy as np
import math
from collections import deque
import json
import base64
from io import BytesIO
from PIL import Image

app = Flask(__name__)

# =====================================================
# Optical Constants
# =====================================================

IRIS_REAL_MM = 11.7
SMOOTH_FRAMES = 8

# =====================================================
# MediaPipe Setup
# =====================================================

try:
    mp_face = mp.solutions.face_mesh
    face_mesh = mp_face.FaceMesh(
        refine_landmarks=True,
        max_num_faces=1,
        min_detection_confidence=0.7,
        min_tracking_confidence=0.7
    )
except AttributeError:
    print("Warning: MediaPipe not properly initialized. Installing may be required.")
    print("Try: pip install --upgrade mediapipe")
    face_mesh = None

# =====================================================
# State (per session - in production use Redis/DB)
# =====================================================

# Store per session/user
sessions = {}

def get_session(session_id='default'):
    if session_id not in sessions:
        sessions[session_id] = {
            'left_iris_hist': deque(maxlen=SMOOTH_FRAMES),
            'right_iris_hist': deque(maxlen=SMOOTH_FRAMES),
            'offsets_mm': {
                "left_top":    [0.0, -5.0],
                "left_bottom": [6.0, 14.0],
                "right_top":   [0.0, -5.0],
                "right_bottom":[-6.0, 14.0],
            }
        }
    return sessions[session_id]

# =====================================================
# Utility Functions
# =====================================================

def dist(p1, p2):
    return math.hypot(p1[0]-p2[0], p1[1]-p2[1])

def process_frame(frame, session_id='default'):
    """Process a frame and return pupil positions and scale"""
    session = get_session(session_id)
    
    h, w = frame.shape[:2]
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    res = face_mesh.process(rgb)

    result = {
        'left_pupil': None,
        'right_pupil': None,
        'px_per_mm': None,
        'offsets': session['offsets_mm']
    }

    if res.multi_face_landmarks:
        lm = res.multi_face_landmarks[0].landmark

        # Get pupil positions
        result['left_pupil'] = {
            'x': lm[468].x * w,
            'y': lm[468].y * h
        }
        result['right_pupil'] = {
            'x': lm[473].x * w,
            'y': lm[473].y * h
        }

        # Calculate iris diameter
        left_iris = dist(
            (lm[469].x * w, lm[469].y * h),
            (lm[471].x * w, lm[471].y * h)
        )
        right_iris = dist(
            (lm[474].x * w, lm[474].y * h),
            (lm[476].x * w, lm[476].y * h)
        )

        if left_iris > 0:
            session['left_iris_hist'].append(left_iris)
        if right_iris > 0:
            session['right_iris_hist'].append(right_iris)

        iris_vals = []
        if session['left_iris_hist']:
            iris_vals.append(np.median(session['left_iris_hist']))
        if session['right_iris_hist']:
            iris_vals.append(np.median(session['right_iris_hist']))

        if iris_vals:
            result['px_per_mm'] = (sum(iris_vals) / len(iris_vals)) / IRIS_REAL_MM

    return result

# =====================================================
# API Endpoints
# =====================================================

@app.route('/process_frame', methods=['POST'])
def api_process_frame():
    """Process a frame from the mobile app"""
    try:
        # Get session ID from headers or use default
        session_id = request.headers.get('X-Session-ID', 'default')
        
        # Get image from request
        if 'image' in request.files:
            file = request.files['image']
            img_bytes = file.read()
            nparr = np.frombuffer(img_bytes, np.uint8)
            frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        elif 'image_base64' in request.json:
            img_base64 = request.json['image_base64']
            img_bytes = base64.b64decode(img_base64)
            nparr = np.frombuffer(img_bytes, np.uint8)
            frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        else:
            return jsonify({'error': 'No image provided'}), 400

        # Process the frame
        result = process_frame(frame, session_id)
        
        return jsonify(result)
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/update_offsets', methods=['POST'])
def api_update_offsets():
    """Update the offsets for progressive lens positioning"""
    try:
        session_id = request.headers.get('X-Session-ID', 'default')
        session = get_session(session_id)
        
        data = request.json
        
        if 'left_bottom' in data:
            session['offsets_mm']['left_bottom'] = data['left_bottom']
        if 'right_bottom' in data:
            session['offsets_mm']['right_bottom'] = data['right_bottom']
        if 'left_top' in data:
            session['offsets_mm']['left_top'] = data['left_top']
        if 'right_top' in data:
            session['offsets_mm']['right_top'] = data['right_top']
        
        # Save to file
        with open(f'offsets_{session_id}.json', 'w') as f:
            json.dump(session['offsets_mm'], f)
        
        return jsonify({
            'success': True,
            'offsets': session['offsets_mm']
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/get_offsets', methods=['GET'])
def api_get_offsets():
    """Get current offsets"""
    try:
        session_id = request.headers.get('X-Session-ID', 'default')
        session = get_session(session_id)
        
        return jsonify({
            'offsets': session['offsets_mm']
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/load_offsets', methods=['POST'])
def api_load_offsets():
    """Load offsets from file"""
    try:
        session_id = request.headers.get('X-Session-ID', 'default')
        session = get_session(session_id)
        
        filename = request.json.get('filename', f'offsets_{session_id}.json')
        
        with open(filename, 'r') as f:
            offsets = json.load(f)
            session['offsets_mm'].update(offsets)
        
        return jsonify({
            'success': True,
            'offsets': session['offsets_mm']
        })
    
    except FileNotFoundError:
        return jsonify({'error': 'Offsets file not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({'status': 'healthy'})

# =====================================================
# Run Server
# =====================================================

if __name__ == '__main__':
    # For production, use a proper WSGI server like gunicorn
    # gunicorn -w 4 -b 0.0.0.0:5000 app:app
    app.run(host='0.0.0.0', port=5000, debug=True)
"""
RideWise Flask Backend - Bike Demand Prediction
- Dual endpoints: /predict/hour and /predict/day
- Models loaded from saved_models/
- Features extracted from model.feature_names_in_
- CORS enabled for React frontend on http://localhost:3000
- No login/authentication (demo mode)
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from joblib import load
import pandas as pd
import numpy as np
import os
import traceback
import logging
from dotenv import load_dotenv

# Google Generative AI SDK (using deprecated but working package)
# Note: google.generativeai is deprecated, but still functional
# For production, consider migrating to google.genai
try:
    import google.generativeai as genai
except ImportError:
    genai = None

app = Flask(__name__)

# Enable CORS for local dev origins (adjust in production)
CORS(app, resources={r"/*": {"origins": [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3001",
    "http://127.0.0.1:3001"
]}})

# Configure logging to stdout for easier debugging in terminals and containers
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# Configuration and model loading
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BASE_DIR)
MODEL_DIR = os.path.join(PROJECT_ROOT, 'saved_models')

# Load .env from project root (if present) so GEMINI_API_KEY is available.
# This will not override environment variables already set in the OS.
load_dotenv(os.path.join(PROJECT_ROOT, '.env'))
load_dotenv(os.path.join(BASE_DIR, '.env'))

# Configure GEMINI API key
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY') or 'AIzaSyBU5kI585RJCGroLK-JrHVQfYoUmt1Bc9Q'
model = None

if genai is None:
    logger.warning("google-generativeai SDK is not installed. Install it with 'pip install google-generativeai'.")
    logger.warning("Chatbot functionality will not be available.")
    model = None
    MODEL_NAME = None
else:
    if GEMINI_API_KEY:
        try:
            logger.info(f"Configuring Gemini API with key: {GEMINI_API_KEY[:10]}...")
            genai.configure(api_key=GEMINI_API_KEY)
            
            # Try different model names - start with most common ones
            model_names = [
                'gemini-pro',
                'gemini-1.5-pro-latest',
                'gemini-1.5-flash-latest',
                'gemini-1.5-pro',
                'gemini-1.5-flash',
                'models/gemini-pro',
                'models/gemini-1.5-pro-latest',
                'models/gemini-1.5-flash-latest'
            ]
            
            model = None
            MODEL_NAME = None
            
            # First, try to list available models to see what's supported
            try:
                available_models = [m.name for m in genai.list_models()]
                logger.info(f"Available Gemini models: {available_models[:5]}...")
                # Filter to generative models only
                generative_models = [m.name for m in genai.list_models() if 'generateContent' in m.supported_generation_methods]
                if generative_models:
                    # Use the first available generative model
                    MODEL_NAME = generative_models[0]
                    logger.info(f"Using model: {MODEL_NAME}")
                    model = genai.GenerativeModel(MODEL_NAME)
                else:
                    logger.warning("No generative models found in available models list")
            except Exception as list_error:
                logger.warning(f"Could not list models: {list_error}, trying common model names...")
                # Fallback: try common model names
                for model_name in model_names:
                    try:
                        model = genai.GenerativeModel(model_name)
                        MODEL_NAME = model_name
                        logger.info(f"Successfully initialized model: {model_name}")
                        break
                    except Exception as model_error:
                        logger.debug(f"Failed to initialize {model_name}: {model_error}")
                        continue
            
            if model is None:
                raise Exception("Could not initialize any Gemini model. Please check your API key and model availability.")
            
            # Test the model with a simple call to verify it works
            try:
                test_response = model.generate_content("Say OK")
                test_text = test_response.text if hasattr(test_response, 'text') else str(test_response)
                logger.info(f"Gemini client initialized successfully with model '{MODEL_NAME}'. Test response: {test_text[:50]}")
            except Exception as test_error:
                logger.warning(f"Model test call failed (but continuing): {test_error}")
                logger.info(f"Gemini client initialized with model '{MODEL_NAME}' (test skipped).")
                
        except Exception as e:
            logger.exception(f"Failed to initialize Gemini client: {e}")
            model = None
            MODEL_NAME = None
            logger.error("Chatbot will not be available due to initialization failure.")
    else:
        model = None
        MODEL_NAME = None
        logger.warning("GEMINI_API_KEY not found in environment. Set it in backend/.env or system environment variables.")

# System prompt used for all chatbot requests
SYSTEM_PROMPT = (
    "You are RideWise Assistant. "
    "Explain bike-sharing demand patterns clearly in simple academic language. "
    "Focus on weather, time, and demand trends."
)

# In-memory chat history
chat_history = []

# Day model path
DAY_MODEL_FILE = os.path.join(MODEL_DIR, 'best_day_model.pkl')

# Hour model path
HOUR_MODEL_FILE = os.path.join(MODEL_DIR, 'best_hour_model.pkl')


def _safe_load_model(path):
    if not os.path.exists(path):
        return None
    try:
        return load(path)
    except Exception:
        traceback.print_exc()
        return None


def _load_day_model_and_features(path):
    model = _safe_load_model(path)
    if model is None:
        print(f"Warning: Model not found at {path}, skipping.")
        return None, []
    if not hasattr(model, 'feature_names_in_'):
        print(f"Warning: Model does not expose `feature_names_in_`, skipping.")
        return None, []
    features = list(model.feature_names_in_)
    return model, features


# Load day model at startup (source of truth: feature_names_in_)
print("Loading day model from:", DAY_MODEL_FILE)
day_model, day_expected_features = _load_day_model_and_features(DAY_MODEL_FILE)
if day_model:
    print(f"Day model loaded - expects {len(day_expected_features)} features")
else:
    print("Day model not loaded")

# Load hour model at startup
print("Loading hour model from:", HOUR_MODEL_FILE)
hour_model, hour_expected_features = _load_day_model_and_features(HOUR_MODEL_FILE)
if hour_model:
    print(f"Hour model loaded - expects {len(hour_expected_features)} features")
else:
    print("Hour model not loaded")


@app.route('/', methods=['GET'])
def root():
    """Root endpoint - API information."""
    return jsonify({
        'service': 'RideWise Backend API',
        'version': '1.0',
        'status': 'running',
        'endpoints': {
            'health': 'GET /health',
            'chat': 'POST /chat',
            'chat_reset': 'POST /chat/reset',
            'predict_day': 'POST /predict/day',
            'predict_hour': 'POST /predict/hour',
            'predict_upload': 'POST /predict/upload',
            'upload_predict': 'POST /upload-predict',
            'dashboard_summary': 'GET /dashboard/summary',
            'feedback': 'POST /feedback, GET /feedback',
            'reviews': 'POST /api/reviews, GET /api/reviews',
            'all_reviews': 'GET /api/reviews/all'
        }
    }), 200


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint - test backend connectivity."""
    model_name = globals().get('MODEL_NAME', None)
    return jsonify({
        'status': 'ok',
        'day_model_loaded': day_model is not None,
        'day_feature_count': len(day_expected_features),
        'hour_model_loaded': hour_model is not None,
        'hour_feature_count': len(hour_expected_features),
        'chatbot_available': model is not None,
        'gemini_sdk_installed': genai is not None,
        'gemini_model': model_name
    }), 200


@app.route('/chat/reset', methods=['POST'])
def reset_chat():
    """Reset chat history."""
    global chat_history
    chat_history = []
    logger.info("Chat history reset")
    return jsonify({"status": "success", "message": "Chat history cleared"}), 200


@app.route('/chat', methods=['POST'])
def chat():
    """Chat endpoint for RideWise Assistant using Gemini API."""
    try:
        if model is None:
            logger.error("Chat endpoint called but model is None")
            return jsonify({
                "error": "Chatbot is not available. Gemini API not configured or initialization failed."
            }), 503

        data = request.get_json()
        if not data:
            return jsonify({"error": "Request body is required"}), 400

        user_msg = data.get("message", "").strip()
        
        if not user_msg:
            return jsonify({"error": "Message is required"}), 400

        logger.info(f"Received chat message: {user_msg[:100]}...")

        # Build conversation history in proper format for Gemini
        conversation = []
        
        # Add system instruction for first message only
        if not chat_history:
            conversation.append({
                "role": "user",
                "parts": [f"{SYSTEM_PROMPT}\n\nUser: {user_msg}"]
            })
        else:
            # Add previous conversation history
            for msg in chat_history:
                role = msg.get("role", "")
                parts = msg.get("parts", [])
                if parts:
                    text = parts[0] if isinstance(parts[0], str) else parts[0].get("text", str(parts[0]))
                    conversation.append({
                        "role": role,
                        "parts": [text]
                    })
            
            # Add current user message
            conversation.append({
                "role": "user",
                "parts": [user_msg]
            })

        try:
            logger.debug(f"Sending {len(conversation)} messages to Gemini")
            
            # Generate response using conversation format
            response = model.generate_content(conversation)
            logger.debug("Received response from Gemini")
            
            # Extract response text
            bot_reply = None
            
            # Try different ways to extract the response text
            if hasattr(response, 'text') and response.text:
                bot_reply = response.text.strip()
            elif hasattr(response, 'candidates') and response.candidates:
                candidate = response.candidates[0]
                if hasattr(candidate, 'content'):
                    content = candidate.content
                    if hasattr(content, 'parts') and content.parts:
                        bot_reply = content.parts[0].text.strip()
                    elif hasattr(content, 'text'):
                        bot_reply = content.text.strip()
            
            if not bot_reply:
                # Fallback: convert entire response to string
                bot_reply = str(response).strip()
                logger.warning("Could not extract text normally, using string conversion")
            
            # Ensure we have a reply
            if not bot_reply or bot_reply == "":
                bot_reply = "I apologize, but I couldn't generate a response. Please try again."
            
            logger.info(f"Generated reply: {bot_reply[:100]}...")
            
            # Save to chat history
            chat_history.append({"role": "user", "parts": [user_msg]})
            chat_history.append({"role": "model", "parts": [bot_reply]})
            
            # Limit chat history to last 20 messages to avoid context overflow
            if len(chat_history) > 20:
                chat_history[:] = chat_history[-20:]

            return jsonify({"reply": bot_reply})
            
        except Exception as gen_error:
            logger.exception(f"Gemini API error: {gen_error}")
            error_details = str(gen_error)
            
            # Handle specific error cases
            if "API_KEY" in error_details.upper() or "403" in error_details or "401" in error_details:
                return jsonify({
                    "error": "Invalid or expired API key. Please check the Gemini API configuration."
                }), 503
            elif "quota" in error_details.lower() or "429" in error_details:
                return jsonify({
                    "error": "API quota exceeded. Please try again later."
                }), 503
            elif "safety" in error_details.lower() or "SAFETY" in error_details:
                return jsonify({
                    "error": "Request was blocked by safety filters. Please rephrase your question."
                }), 400
            elif "500" in error_details or "503" in error_details:
                return jsonify({
                    "error": "Gemini API service is temporarily unavailable. Please try again later."
                }), 503
            else:
                # Return generic error
                logger.error(f"Unexpected Gemini error: {error_details}")
                return jsonify({
                    "error": f"An error occurred: {error_details[:200]}"
                }), 500

    except Exception as e:
        logger.exception(f"Chat endpoint error: {e}")
        return jsonify({
            "error": "Chatbot is temporarily unavailable. Please try again later."
        }), 500


# Allowed UI inputs (exactly these 8)
DAY_UI_FIELDS = ['dteday', 'season', 'holiday', 'workingday', 'weathersit', 'temp', 'atemp', 'hum']


@app.route('/predict/day', methods=['POST', 'OPTIONS'])
def predict_day():
    """
    Day-level prediction endpoint.

    Strict behavior:
    - Accept only the 8 UI inputs listed in `DAY_UI_FIELDS`.
    - Compute date-derived features (yr, mnth, weekday, quarter, is_weekend).
    - Compute cyclical features for month and weekday.
    - Compute derived features: is_peak_season, temp_humidity, temp_windspeed (0), weather_severity.
    - Remove raw `dteday` and reindex strictly to `day_expected_features`.
    - Return JSON: { "prediction": value }
    """
    if request.method == 'OPTIONS':
        return '', 204

    try:
        payload = request.get_json(force=True)
        print("\n[/predict/day] Received payload:", payload)

        if not payload:
            return jsonify({'error': 'No JSON body provided'}), 400

        # Enforce UI inputs only
        inputs = {k: payload.get(k) for k in DAY_UI_FIELDS}

        # Verify required fields present (treat empty string as missing)
        missing = [k for k, v in inputs.items() if v is None or (isinstance(v, str) and v.strip() == "")] 
        if missing:
            return jsonify({'error': f'Missing required inputs: {missing}'}), 400

        # Store values needed for dashboard update
        weathersit_val = inputs.get('weathersit', '1')
        
        # Build DataFrame from inputs
        df = pd.DataFrame([inputs])

        # Parse and derive date features
        try:
            dt = pd.to_datetime(df.at[0, 'dteday'])
        except Exception as e:
            return jsonify({'error': f'Invalid dteday format: {e}'}), 400

        # Mandatory date-derived features
        df['yr'] = dt.year
        df['mnth'] = dt.month
        df['weekday'] = dt.weekday()
        df['quarter'] = (dt.month - 1) // 3 + 1
        df['is_weekend'] = 1 if df.at[0, 'weekday'] >= 5 else 0

        # Cyclical encodings (day model expects these if present in feature list)
        df['mnth_sin'] = np.sin(2 * np.pi * df['mnth'] / 12)
        df['mnth_cos'] = np.cos(2 * np.pi * df['mnth'] / 12)
        df['weekday_sin'] = np.sin(2 * np.pi * df['weekday'] / 7)
        df['weekday_cos'] = np.cos(2 * np.pi * df['weekday'] / 7)

        # Derived features
        df['is_peak_season'] = 1 if int(df.at[0, 'mnth']) in (6, 7, 8) else 0
        # temp_humidity (temp * hum)
        df['temp_humidity'] = pd.to_numeric(df['temp'], errors='coerce') * pd.to_numeric(df['hum'], errors='coerce')
        # temp_windspeed: not provided in day UI, set to 0 as required
        df['temp_windspeed'] = 0
        # weather_severity mirrors weathersit
        df['weather_severity'] = df['weathersit']

        # Remove raw dteday before prediction
        df = df.drop(columns=['dteday'])

        # Ensure numeric columns are properly typed
        numeric_cols = ['season', 'holiday', 'workingday', 'weathersit', 'temp', 'atemp', 'hum',
                        'yr', 'mnth', 'weekday', 'quarter', 'is_weekend',
                        'mnth_sin', 'mnth_cos', 'weekday_sin', 'weekday_cos',
                        'is_peak_season', 'temp_humidity', 'temp_windspeed', 'weather_severity']
        for c in numeric_cols:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)

        # Reindex strictly to expected features (only source of truth)
        df_reindexed = df.reindex(columns=day_expected_features, fill_value=0)

        if len(df_reindexed.columns) != len(day_expected_features):
            return jsonify({'error': f'Feature alignment error: prepared {len(df_reindexed.columns)} features, expected {len(day_expected_features)}'}), 500

        # Prediction
        try:
            X = df_reindexed.values
            preds = day_model.predict(X)
            pred_value = float(preds[0])
            pred_value = max(0.0, pred_value)
            print(f"[/predict/day] Prediction: {pred_value}")
            
            # Update dashboard summary (in-memory)
            from datetime import datetime
            global last_prediction
            last_prediction = {
                "predicted_demand": round(pred_value, 2),
                "prediction_type": "Daily",
                "weather_impact": _calculate_weather_impact(weathersit_val),
                "peak_status": _calculate_peak_status(demand=int(pred_value)),
                "timestamp": datetime.now().isoformat()
            }
            
            return jsonify({'prediction': round(pred_value, 2)}), 200
        except Exception as e:
            print(f"[/predict/day] Model prediction error: {e}")
            traceback.print_exc()
            return jsonify({'error': f'Prediction failed: {e}'}), 500

    except Exception as e:
        print(f"[/predict/day] Unexpected error: {e}")
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500



# Allowed UI inputs for HOUR model (no windspeed - derived by backend)
HOUR_UI_FIELDS = ['dteday', 'hr', 'season', 'holiday', 'workingday', 'weathersit', 'temp', 'atemp', 'hum']


@app.route('/predict/hour', methods=['POST', 'OPTIONS'])
def predict_hour():
    """
    Hour-level prediction endpoint.

    Strict behavior:
    - Accept only the 10 UI inputs listed in `HOUR_UI_FIELDS`.
    - Compute date-derived features (yr, mnth, weekday, quarter, is_weekend) from dteday.
    - Compute cyclical features for month, weekday, and hour if expected by model.
    - Compute derived features: is_peak_season, temp_humidity, temp_windspeed, weather_severity.
    - Remove raw `dteday` and reindex strictly to `hour_expected_features`.
    - Return JSON: { "prediction": value }
    """
    if request.method == 'OPTIONS':
        return '', 204

    try:
        payload = request.get_json(force=True)
        print("\n[/predict/hour] Received payload:", payload)

        if not payload:
            return jsonify({'error': 'No JSON body provided'}), 400

        # Enforce UI inputs only
        inputs = {k: payload.get(k) for k in HOUR_UI_FIELDS}

        # Verify required fields present (treat empty string as missing)
        missing = [k for k, v in inputs.items() if v is None or (isinstance(v, str) and v.strip() == "")] 
        if missing:
            return jsonify({'error': f'Missing required inputs: {missing}'}), 400

        # Store values needed for dashboard update
        weathersit_val = inputs.get('weathersit', '1')
        hr_val = int(inputs.get('hr', 0))
        
        # Build DataFrame from inputs
        df = pd.DataFrame([inputs])

        # Parse and derive date features
        try:
            dt = pd.to_datetime(df.at[0, 'dteday'])
        except Exception as e:
            return jsonify({'error': f'Invalid dteday format: {e}'}), 400

        # Mandatory date-derived features
        df['yr'] = dt.year
        df['mnth'] = dt.month
        df['weekday'] = dt.weekday()
        df['quarter'] = (dt.month - 1) // 3 + 1
        df['is_weekend'] = 1 if df.at[0, 'weekday'] >= 5 else 0

        # Cyclical encodings for hour model
        df['mnth_sin'] = np.sin(2 * np.pi * df['mnth'] / 12)
        df['mnth_cos'] = np.cos(2 * np.pi * df['mnth'] / 12)
        df['weekday_sin'] = np.sin(2 * np.pi * df['weekday'] / 7)
        df['weekday_cos'] = np.cos(2 * np.pi * df['weekday'] / 7)
        
        # Hour cyclical encoding (if expected by model)
        hr_numeric = pd.to_numeric(df['hr'], errors='coerce').fillna(0).astype(int)
        df['hr_sin'] = np.sin(2 * np.pi * hr_numeric / 24)
        df['hr_cos'] = np.cos(2 * np.pi * hr_numeric / 24)

        # Derived features
        df['is_peak_season'] = 1 if int(df.at[0, 'mnth']) in (6, 7, 8) else 0
        # temp_humidity (temp * hum)
        df['temp_humidity'] = pd.to_numeric(df['temp'], errors='coerce') * pd.to_numeric(df['hum'], errors='coerce')
        # temp_windspeed: not provided in hour UI, set to 0 as required
        df['windspeed'] = 0
        df['temp_windspeed'] = pd.to_numeric(df['temp'], errors='coerce') * 0
        # weather_severity mirrors weathersit
        df['weather_severity'] = df['weathersit']

        # Remove raw dteday before prediction
        df = df.drop(columns=['dteday'])

        # Ensure numeric columns are properly typed
        numeric_cols = ['season', 'holiday', 'workingday', 'weathersit', 'temp', 'atemp', 'hum', 'windspeed', 'hr',
                        'yr', 'mnth', 'weekday', 'quarter', 'is_weekend',
                        'mnth_sin', 'mnth_cos', 'weekday_sin', 'weekday_cos', 'hr_sin', 'hr_cos',
                        'is_peak_season', 'temp_humidity', 'temp_windspeed', 'weather_severity']
        for c in numeric_cols:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)

        # Reindex strictly to expected features (only source of truth)
        df_reindexed = df.reindex(columns=hour_expected_features, fill_value=0)

        if len(df_reindexed.columns) != len(hour_expected_features):
            return jsonify({'error': f'Feature alignment error: prepared {len(df_reindexed.columns)} features, expected {len(hour_expected_features)}'}), 500

        # Prediction
        try:
            X = df_reindexed.values
            preds = hour_model.predict(X)
            pred_value = float(preds[0])
            pred_value = max(0.0, pred_value)
            print(f"[/predict/hour] Prediction: {pred_value}")
            
            # Update dashboard summary (in-memory)
            from datetime import datetime
            global last_prediction
            last_prediction = {
                "predicted_demand": round(pred_value, 2),
                "prediction_type": "Hourly",
                "weather_impact": _calculate_weather_impact(weathersit_val),
                "peak_status": _calculate_peak_status(hour=hr_val, demand=int(pred_value)),
                "timestamp": datetime.now().isoformat()
            }
            
            return jsonify({'prediction': round(pred_value, 2)}), 200
        except Exception as e:
            print(f"[/predict/hour] Model prediction error: {e}")
            traceback.print_exc()
            return jsonify({'error': f'Prediction failed: {e}'}), 500

    except Exception as e:
        print(f"[/predict/hour] Unexpected error: {e}")
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/predict/upload', methods=['POST'])
def predict_upload():
    """
    POST endpoint for file upload prediction.
    
    Accepts multipart/form-data with 'file' field.
    Supports .csv files with weather data.
    Uses first row for prediction.
    """
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file uploaded'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        # Validate file extension
        if not file.filename.lower().endswith(('.csv', '.txt')):
            return jsonify({'error': 'Invalid file type. Only .csv and .txt files are supported'}), 400
        
        if file.filename.lower().endswith('.txt'):
            return jsonify({'error': 'TXT format supported only for structured key:value data'}), 400
        
        # Read CSV file
        try:
            df = pd.read_csv(file)
            if df.empty:
                return jsonify({'error': 'CSV file is empty'}), 400
            
            # Use only first row
            row = df.iloc[0]
            
            # Extract required columns
            required_cols = ['temp', 'hum', 'weathersit', 'workingday']
            missing_cols = [col for col in required_cols if col not in df.columns]
            if missing_cols:
                return jsonify({'error': f'Missing required columns: {missing_cols}'}), 400
            
            # Build inputs dict
            inputs = {
                'dteday': '2024-01-01',  # Dummy date
                'season': 1,  # Default season
                'holiday': 0,  # Default
                'workingday': int(row['workingday']),
                'weathersit': int(row['weathersit']),
                'temp': float(row['temp']),
                'atemp': float(row['temp']),  # Use temp if atemp not available
                'hum': float(row['hum'])
            }
            
            # Optional windspeed
            if 'windspeed' in df.columns:
                inputs['windspeed'] = float(row['windspeed'])
            
        except Exception as e:
            return jsonify({'error': f'Error parsing CSV file: {str(e)}'}), 400
        
        # Build DataFrame from inputs
        df_pred = pd.DataFrame([inputs])
        
        # Parse and derive date features
        try:
            dt = pd.to_datetime(df_pred.at[0, 'dteday'])
        except Exception as e:
            return jsonify({'error': f'Invalid dteday format: {e}'}), 400
        
        # Mandatory date-derived features
        df_pred['yr'] = dt.year
        df_pred['mnth'] = dt.month
        df_pred['weekday'] = dt.weekday()
        df_pred['quarter'] = (dt.month - 1) // 3 + 1
        df_pred['is_weekend'] = 1 if df_pred.at[0, 'weekday'] >= 5 else 0
        
        # Cyclical encodings
        df_pred['mnth_sin'] = np.sin(2 * np.pi * df_pred['mnth'] / 12)
        df_pred['mnth_cos'] = np.cos(2 * np.pi * df_pred['mnth'] / 12)
        df_pred['weekday_sin'] = np.sin(2 * np.pi * df_pred['weekday'] / 7)
        df_pred['weekday_cos'] = np.cos(2 * np.pi * df_pred['weekday'] / 7)
        
        # Derived features
        df_pred['is_peak_season'] = 1 if int(df_pred.at[0, 'mnth']) in (6, 7, 8) else 0
        df_pred['temp_humidity'] = pd.to_numeric(df_pred['temp'], errors='coerce') * pd.to_numeric(df_pred['hum'], errors='coerce')
        df_pred['temp_windspeed'] = 0  # Set to 0 as per day model requirements
        df_pred['weather_severity'] = df_pred['weathersit']
        
        # Remove raw dteday before prediction
        df_pred = df_pred.drop(columns=['dteday'])
        
        # Ensure numeric columns are properly typed
        numeric_cols = ['season', 'holiday', 'workingday', 'weathersit', 'temp', 'atemp', 'hum',
                        'yr', 'mnth', 'weekday', 'quarter', 'is_weekend',
                        'mnth_sin', 'mnth_cos', 'weekday_sin', 'weekday_cos',
                        'is_peak_season', 'temp_humidity', 'temp_windspeed', 'weather_severity']
        for c in numeric_cols:
            if c in df_pred.columns:
                df_pred[c] = pd.to_numeric(df_pred[c], errors='coerce').fillna(0)
        
        # Reindex strictly to expected features
        df_reindexed = df_pred.reindex(columns=day_expected_features, fill_value=0)
        
        if len(df_reindexed.columns) != len(day_expected_features):
            return jsonify({'error': f'Feature alignment error: prepared {len(df_reindexed.columns)} features, expected {len(day_expected_features)}'}), 500
        
        # Prediction
        try:
            X = df_reindexed.values
            preds = day_model.predict(X)
            pred_value = float(preds[0])
            pred_value = max(0.0, pred_value)
            
            return jsonify({
                'predicted_demand': round(pred_value, 2),
                'source': 'file_upload'
            }), 200
        except Exception as e:
            print(f"[/predict/upload] Model prediction error: {e}")
            traceback.print_exc()
            return jsonify({'error': f'Prediction failed: {e}'}), 500
    
    except Exception as e:
        print(f"[/predict/upload] Unexpected error: {e}")
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/upload-predict', methods=['POST'])
def predict_from_file():
    if request.method == 'OPTIONS':
        return '', 204
    """
    POST endpoint for TXT file upload prediction with mode selection.
    
    Accepts multipart/form-data with 'file' (TXT only) and 'mode' ("hour" or "day").
    Parses key:value pairs from TXT file.
    Auto-fills missing features with 0.
    """
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file uploaded'}), 400
        
        file = request.files['file']
        
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        # Validate file extension (TXT only)
        if not file.filename.lower().endswith('.txt'):
            return jsonify({'error': 'Invalid file type. Only .txt files are supported'}), 400
        
        # Get mode from form data, default to auto
        mode_param = request.form.get('mode', 'auto')
        if mode_param not in ['auto', 'hour', 'day']:
            return jsonify({'error': 'Invalid mode. Must be auto, hour, or day'}), 400
        
        # Parse TXT file
        try:
            content = file.read().decode('utf-8')
            lines = content.strip().split('\n')
            
            # Key mapping for user-friendly names to model feature names
            key_mapping = {
                'hour': 'hr',
                'humidity': 'hum',
                'weather': 'weathersit',
                'working_day': 'workingday',
                'temperature': 'temp',
                'season': 'season',
                'holiday': 'holiday',
                'workingday': 'workingday',
                'windspeed': 'windspeed',
                'atemp': 'atemp'
            }
            
            parsed_inputs = {}
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                if ':' not in line:
                    return jsonify({'error': 'Invalid TXT format. Use key:value pairs only.'}), 400
                key, value = line.split(':', 1)
                key = key.strip().lower()  # Normalize to lowercase
                value = value.strip()
                
                # Map user-friendly keys to model keys
                key = key_mapping.get(key, key)
                
                try:
                    # Try to convert to float, then int if it's a whole number
                    num_value = float(value)
                    if num_value == int(num_value):
                        num_value = int(num_value)
                    parsed_inputs[key] = num_value
                except ValueError:
                    return jsonify({'error': 'Invalid TXT format. Values must be numeric.'}), 400
            
            if not parsed_inputs:
                return jsonify({'error': 'TXT file is empty or contains no valid key:value pairs'}), 400
            
            # Determine mode
            if mode_param == 'auto':
                mode = 'hour' if 'hr' in parsed_inputs else 'day'
            else:
                mode = mode_param
                if mode == 'hour' and 'hr' not in parsed_inputs:
                    return jsonify({'error': 'Hourly mode selected but no hour (hr) provided in file'}), 400
                if mode == 'day' and 'hr' in parsed_inputs:
                    # Remove hr if present for day mode
                    parsed_inputs.pop('hr', None)
            
            # Validate required features based on mode
            required_keys = ['temp', 'hum', 'weathersit']
            if mode == 'hour':
                required_keys.append('hr')
            
            missing_keys = [k for k in required_keys if k not in parsed_inputs]
            if missing_keys:
                return jsonify({'error': f'Missing required features for {mode} prediction: {missing_keys}'}), 400
                
        except Exception as e:
            return jsonify({'error': f'Error parsing TXT file: {str(e)}'}), 400
        
        # Select model and features based on mode
        if mode == 'hour':
            model = hour_model
            expected_features = hour_expected_features
        else:  # day
            model = day_model
            expected_features = day_expected_features
        
        if model is None:
            return jsonify({'error': f'{mode.capitalize()} model not loaded'}), 500
        
        # Create DataFrame with parsed inputs
        df = pd.DataFrame([parsed_inputs])
        
        # Assume default date for derived features (summer day)
        dt = pd.to_datetime('2024-06-15')  # June 15, 2024 (Saturday)
        
        # Mandatory date-derived features
        df['yr'] = dt.year
        df['mnth'] = dt.month
        df['weekday'] = dt.weekday()
        df['quarter'] = (dt.month - 1) // 3 + 1
        df['is_weekend'] = 1 if df.at[0, 'weekday'] >= 5 else 0
        
        # Cyclical encodings
        df['mnth_sin'] = np.sin(2 * np.pi * df['mnth'] / 12)
        df['mnth_cos'] = np.cos(2 * np.pi * df['mnth'] / 12)
        df['weekday_sin'] = np.sin(2 * np.pi * df['weekday'] / 7)
        df['weekday_cos'] = np.cos(2 * np.pi * df['weekday'] / 7)
        
        # Derived features
        df['is_peak_season'] = 1 if int(df.at[0, 'mnth']) in (6, 7, 8) else 0
        df['temp_humidity'] = pd.to_numeric(df['temp'], errors='coerce') * pd.to_numeric(df['hum'], errors='coerce')
        df['weather_severity'] = df['weathersit']
        
        if mode == 'hour':
            # Hour cyclical encoding
            hr_numeric = pd.to_numeric(df['hr'], errors='coerce').fillna(12)
            df['hr_sin'] = np.sin(2 * np.pi * hr_numeric / 24)
            df['hr_cos'] = np.cos(2 * np.pi * hr_numeric / 24)
            df['windspeed'] = 0
            df['temp_windspeed'] = pd.to_numeric(df['temp'], errors='coerce') * 0
        else:
            # For day mode, remove 'hr' if present
            if 'hr' in df.columns:
                df = df.drop(columns=['hr'])
            df['temp_windspeed'] = 0
        
        # Ensure numeric columns are properly typed
        numeric_cols = [col for col in df.columns if col in expected_features]
        for c in numeric_cols:
            df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)
        
        # Reindex to expected features, fill missing with 0
        df_reindexed = df.reindex(columns=expected_features, fill_value=0)
        
        if len(df_reindexed.columns) != len(expected_features):
            return jsonify({'error': 'Feature alignment error'}), 500
        
        # Prediction
        try:
            X = df_reindexed.values
            preds = model.predict(X)
            pred_value = float(preds[0])
            pred_value = max(0.0, pred_value)
            
            return jsonify({
                'mode': mode,
                'parsed_inputs': parsed_inputs,
                'prediction': round(pred_value, 2)
            }), 200
        except Exception as e:
            print(f"[/predict/from-file] Model prediction error: {e}")
            traceback.print_exc()
            return jsonify({'error': f'Prediction failed: {e}'}), 500
    
    except Exception as e:
        print(f"[/predict/from-file] Unexpected error: {e}")
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


# ============================================================================
# IN-MEMORY STORAGE: Dashboard Summary & Feedback
# ============================================================================

# Track last prediction for dynamic dashboard
last_prediction = {
    "predicted_demand": None,
    "prediction_type": None,
    "weather_impact": None,
    "peak_status": None,
    "timestamp": None
}

# Store user feedback (in-memory list)
feedback_list = []

# Store user reviews (in-memory dict: user_email -> list of reviews)
reviews_db = {}


def _calculate_weather_impact(weathersit: str) -> str:
    """Calculate weather impact level based on weather situation code."""
    try:
        code = int(weathersit)
        if code == 1:
            return "Low"      # Clear / Sunny
        elif code == 2:
            return "Medium"   # Cloudy / Misty
        elif code == 3:
            return "High"     # Light Rain / Snow
        else:
            return "High"     # Heavy Rain / Storm
    except:
        return "Medium"


def _calculate_peak_status(hour: int = None, demand: int = None) -> str:
    """Calculate peak status based on hour and demand level."""
    if demand is None:
        return "Normal"
    
    # Peak hours: 7-9 AM, 4-7 PM (high demand typical)
    peak_hours = [7, 8, 9, 16, 17, 18, 19]
    
    if demand > 400:
        return "Peak"
    elif demand > 200:
        return "Normal"
    else:
        return "Off-Peak"


@app.route('/dashboard/summary', methods=['GET'])
def get_dashboard_summary():
    """
    GET endpoint to retrieve the last prediction summary for dashboard.
    
    Returns:
    {
        "predicted_demand": number or null,
        "prediction_type": "Hourly" or "Daily" or null,
        "weather_impact": "Low" | "Medium" | "High" or null,
        "peak_status": "Peak" | "Normal" | "Off-Peak" or null,
        "timestamp": ISO string or null
    }
    """
    return jsonify(last_prediction), 200


@app.route('/feedback', methods=['POST', 'OPTIONS'])
def submit_feedback():
    """
    POST endpoint to submit user feedback.
    
    Request body:
    {
        "rating": 1-5,
        "comment": "feedback text"
    }
    
    Returns:
    {
        "status": "success"
    }
    """
    if request.method == 'OPTIONS':
        return '', 204
    
    try:
        payload = request.get_json(force=True)
        
        if not payload:
            return jsonify({'error': 'No JSON body provided'}), 400
        
        # Validate required fields
        rating = payload.get('rating')
        comment = payload.get('comment', '').strip()
        
        if rating is None or not comment:
            return jsonify({'error': 'Missing rating or comment'}), 400
        
        try:
            rating = int(rating)
            if rating < 1 or rating > 5:
                return jsonify({'error': 'Rating must be between 1 and 5'}), 400
        except (ValueError, TypeError):
            return jsonify({'error': 'Rating must be an integer'}), 400
        
        # Store feedback with timestamp
        from datetime import datetime
        feedback_entry = {
            'rating': rating,
            'comment': comment,
            'timestamp': datetime.now().isoformat()
        }
        
        feedback_list.append(feedback_entry)
        print(f"[Feedback] Received: {rating}★ - {comment[:50]}...")
        
        return jsonify({'status': 'success'}), 201
    
    except Exception as e:
        print(f"[Feedback] Error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/feedback', methods=['GET'])
def get_feedback():
    """
    GET endpoint to retrieve all feedback entries.
    
    Returns:
    {
        "feedback": [
            { "rating": 5, "comment": "...", "timestamp": "..." },
            ...
        ]
    }
    """
    return jsonify({'feedback': feedback_list}), 200


@app.route('/api/reviews', methods=['POST', 'OPTIONS'])
def submit_review():
    """
    POST endpoint to submit user review.
    
    Request body:
    {
        "user_email": "user@example.com",
        "rating": 1-5,
        "comment": "review text"
    }
    
    Returns:
    {
        "status": "success",
        "review_id": 123
    }
    """
    if request.method == 'OPTIONS':
        return '', 204
    
    try:
        payload = request.get_json(force=True)
        
        if not payload:
            return jsonify({'error': 'No JSON body provided'}), 400
        
        # Validate required fields
        user_email = payload.get('user_email', '').strip()
        rating = payload.get('rating')
        comment = payload.get('comment', '').strip()
        
        if not user_email or rating is None or not comment:
            return jsonify({'error': 'Missing user_email, rating, or comment'}), 400
        
        try:
            rating = int(rating)
            if rating < 1 or rating > 5:
                return jsonify({'error': 'Rating must be between 1 and 5'}), 400
        except (ValueError, TypeError):
            return jsonify({'error': 'Rating must be an integer'}), 400
        
        # Initialize user reviews if not exists
        if user_email not in reviews_db:
            reviews_db[user_email] = []
        
        # Generate review ID
        review_id = len(reviews_db[user_email]) + 1
        
        # Store review with timestamp
        from datetime import datetime
        review_entry = {
            'id': review_id,
            'rating': rating,
            'comment': comment,
            'timestamp': datetime.now().isoformat()
        }
        
        reviews_db[user_email].append(review_entry)
        print(f"[Review] Received from {user_email}: {rating}★ - {comment[:50]}...")
        
        return jsonify({'status': 'success', 'review_id': review_id}), 201
    
    except Exception as e:
        print(f"[Review] Error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reviews', methods=['GET'])
def get_reviews():
    """
    GET endpoint to retrieve user reviews.
    
    Query params:
    - user_email: string
    
    Returns:
    {
        "reviews": [
            { "id": 1, "rating": 5, "comment": "...", "timestamp": "..." },
            ...
        ]
    }
    """
    try:
        user_email = request.args.get('user_email', '').strip()
        if not user_email:
            return jsonify({'error': 'user_email query parameter required'}), 400
        
        user_reviews = reviews_db.get(user_email, [])
        return jsonify({'reviews': user_reviews}), 200
    
    except Exception as e:
        print(f"[Review] Error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reviews/all', methods=['GET'])
def get_all_reviews():
    """
    GET endpoint to retrieve all reviews from all users.
    
    Returns:
    {
        "reviews": [
            { "user_email": "...", "id": 1, "rating": 5, "comment": "...", "timestamp": "..." },
            ...
        ]
    }
    """
    try:
        all_reviews = []
        for user_email, user_reviews in reviews_db.items():
            for review in user_reviews:
                all_reviews.append({
                    "user_email": user_email,
                    "id": review["id"],
                    "rating": review["rating"],
                    "comment": review["comment"],
                    "timestamp": review["timestamp"]
                })
        
        # Sort by timestamp descending (latest first)
        all_reviews.sort(key=lambda x: x["timestamp"], reverse=True)
        
        return jsonify({'reviews': all_reviews}), 200
    
    except Exception as e:
        print(f"[Review] Error: {e}")
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"\n{'='*60}")
    print("RideWise Backend Server Starting")
    print(f"{'='*60}")
    print(f"Server: http://0.0.0.0:{port}")
    print(f"Health: GET http://localhost:{port}/health")
    print(f"Chat: POST http://localhost:{port}/chat")
    print(f"Daily Predict: POST http://localhost:{port}/predict/day")
    print(f"Hour Predict: POST http://localhost:{port}/predict/hour")
    print(f"Dashboard: GET http://localhost:{port}/dashboard/summary")
    print(f"Feedback: POST http://localhost:{port}/feedback")
    print(f"Reviews: POST/GET http://localhost:{port}/api/reviews")
    print(f"All Reviews: GET http://localhost:{port}/api/reviews/all")
    print(f"CORS: Enabled for http://localhost:3000")
    print(f"{'='*60}\n")
    app.run(host='0.0.0.0', port=port, debug=True)

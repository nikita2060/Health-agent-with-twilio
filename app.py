from flask import Flask, request, jsonify, render_template, send_file
from flask_cors import CORS
from werkzeug.utils import secure_filename
from config import Config
from sarvam_client import SarvamAIClient

from medical_ai import MedicalAI
from twilio_handler import TwilioHandler
import os
import tempfile

app = Flask(__name__)
CORS(app)

# Initialize clients
sarvam_client = None

medical_ai = MedicalAI()
twilio_handler = TwilioHandler()

def init_sarvam_client():
    """Initialize Sarvam AI client"""
    global sarvam_client
    api_key = Config.SARVAM_API_KEY
    if not api_key:
        print("[WARNING] SARVAM_API_KEY not found")
        return False
    
    sarvam_client = SarvamAIClient(api_key)
    return True

@app.route('/')
def index():
    """Main page"""
    return render_template('index.html', 
                         languages=Config.LANGUAGE_NAMES,
                         supported_languages=Config.SUPPORTED_LANGUAGES)

@app.route('/api/health')
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'message': 'Multilingual AI Doctor is running',
        'sarvam_ready': sarvam_client is not None,
        'gemini_ready': getattr(Config, 'GEMINI_API_KEY', None) is not None
    })

@app.route('/api/consult', methods=['POST'])
def text_consultation():
    """Text-based medical consultation"""
    try:
        data = request.get_json()
        query = data.get('query', '').strip()
        phone_number = data.get('phone_number')
        language = data.get('language')  # Don't default to 'en' - let detection handle it
        
        if not query:
            return jsonify({'error': 'Query is required'}), 400
        
        # Detect language only if not explicitly provided (None, null, or 'auto')
        if not language or language == 'auto' or language == 'null':
            language = sarvam_client.detect_language(query) if sarvam_client else 'en'
            print(f"[INFO] Auto-detected language: {language}")
        else:
            # Language is explicitly set, use it as-is
            print(f"[INFO] Using provided language: {language}")
        
        print(f"[INFO] Text consultation - Query: {query[:60]}... Language: {language}")
        
        # Generate medical response
        response = medical_ai.generate_medical_response(query, language)
        
        # Generate audio response
        audio_response = None
        if sarvam_client:
            audio_response = sarvam_client.text_to_speech(response, language)
        
        result = {
            'success': True,
            'query': query,
            'response': response,
            'detected_language': language,
            'language_name': Config.LANGUAGE_NAMES.get(language, 'Unknown'),
            'has_audio': audio_response is not None
        }
        
        if audio_response:
            with tempfile.NamedTemporaryFile(delete=False, suffix='.wav') as f:
                f.write(audio_response)
                f.write(audio_response)
                result['audio_url'] = f'/api/download-audio/{os.path.basename(f.name)}'
        
        # Send SMS if phone number provided
        if phone_number and response:
            try:
                # Format message to be concise
                sms_body = f"Dr. Sarvam Consult:\n{response[:1400]}" # Twilio has char limit awareness but good to truncate if huge
                # Actually let's just send it, Twilio handles segmentation usually, or we can send a summary. 
                # For now sending the response.
                if twilio_handler.send_sms(phone_number, sms_body):
                    result['sms_sent'] = True
                    print(f"[INFO] SMS sent to {phone_number}")
                else:
                    result['sms_sent'] = False
            except Exception as e:
                print(f"[ERROR] SMS sending failed: {e}")
                result['sms_sent'] = False
                result['sms_error'] = str(e)
        
        return jsonify(result)
        
    except Exception as e:
        print(f"[ERROR] Text consultation: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/audio-consult', methods=['POST'])
def audio_consultation():
    """Audio-based medical consultation"""
    try:
        if 'audio' not in request.files:
            return jsonify({'error': 'Audio file required'}), 400
        
        if 'audio' not in request.files:
            return jsonify({'error': 'Audio file required'}), 400
        
        audio_file = request.files['audio']
        phone_number = request.form.get('phone_number')
        if not audio_file:
            return jsonify({'error': 'No audio file'}), 400
        
        if not sarvam_client:
            return jsonify({'error': 'Sarvam client not ready'}), 500
        
        print(f"[INFO] Audio consultation - File: {audio_file.filename}")
        
        # Save audio temporarily
        with tempfile.NamedTemporaryFile(delete=False, suffix='.webm') as temp:
            audio_file.save(temp.name)
            temp_path = temp.name
        
        try:
            # Speech to text
            transcript = sarvam_client.speech_to_text(temp_path)
            if not transcript:
                return jsonify({'error': 'Failed to transcribe audio'}), 400
            
            print(f"[INFO] Transcript: {transcript}")
            
            # Detect language
            detected_language = sarvam_client.detect_language(transcript) or 'en'
            print(f"[INFO] Detected language: {detected_language}")
            
            # Generate medical response
            response = medical_ai.generate_medical_response(transcript, detected_language)
            
            # Text to speech
            audio_response = sarvam_client.text_to_speech(response, detected_language)
            
            result = {
                'success': True,
                'transcript': transcript,
                'response': response,
                'detected_language': detected_language,
                'language_name': Config.LANGUAGE_NAMES.get(detected_language, 'Unknown'),
                'has_audio': audio_response is not None
            }
            
            if audio_response:
                with tempfile.NamedTemporaryFile(delete=False, suffix='.wav') as f:
                    f.write(audio_response)
                result['audio_url'] = f'/api/download-audio/{os.path.basename(f.name)}'
            
            # Send SMS if phone number provided
            if phone_number and response:
                try:
                    sms_body = f"Dr. Sarvam Consult:\n{response[:1400]}"
                    if twilio_handler.send_sms(phone_number, sms_body):
                        result['sms_sent'] = True
                        print(f"[INFO] SMS sent to {phone_number}")
                    else:
                        result['sms_sent'] = False
                except Exception as e:
                    print(f"[ERROR] SMS sending failed: {e}")
                    result['sms_sent'] = False
            
            return jsonify(result)
            
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
    
    except Exception as e:
        print(f"[ERROR] Audio consultation: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/download-audio/<filename>')
def download_audio(filename):
    """Download generated audio"""
    try:
        filename = secure_filename(filename)
        file_path = os.path.join(tempfile.gettempdir(), filename)
        
        if not os.path.exists(file_path):
            return jsonify({'error': 'File not found'}), 404
        
        return send_file(file_path, mimetype='audio/wav')
    
    except Exception as e:
        print(f"[ERROR] Download audio: {e}")
        return jsonify({'error': str(e)}), 500

@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({'error': 'Internal server error'}), 500

if __name__ == '__main__':
    if not init_sarvam_client():
        print("[WARNING] Sarvam client initialization failed")
    
    if not os.path.exists('templates'):
        os.makedirs('templates')
    if not os.path.exists('static'):
        os.makedirs('static')
    
    app.run(
        host='0.0.0.0',
        port=Config.PORT,
        debug=Config.FLASK_ENV == 'development'
    )
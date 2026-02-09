import requests
import json
import base64
import os
import tempfile
from typing import Optional, Dict, Any
from config import Config

# Add a light local language detector fallback
try:
    from langdetect import detect
except Exception:
    detect = None

class SarvamAIClient:
    """Client for interacting with Sarvam AI APIs"""
    
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://api.sarvam.ai"
        self.headers = {
            "api-subscription-key": api_key,
            "Content-Type": "application/json"
        }
    
    def detect_language(self, text: str) -> Optional[str]:
        """Detect the language of input text. Try Sarvam API first, fallback to langdetect."""
        try:
            url = f"{self.base_url}/detect-language"
            payload = {"input": text}
            response = requests.post(url, headers=self.headers, json=payload, timeout=8)
            response.raise_for_status()
            result = response.json()
            detected = result.get("language_code") or result.get("language") or "en"
            # map to short codes if needed
            mapping = {'hin': 'hi', 'hi': 'hi', 'eng': 'en', 'en': 'en', 'ben': 'bn'}
            return mapping.get(detected, detected[:2])
        except Exception as e:
            print(f"[WARNING] Language detection via Sarvam failed: {e}. Falling back to langdetect.")
            try:
                if detect:
                    lang = detect(text)
                    # map language codes
                    if lang.startswith("hi"):
                        return "hi"
                    if lang.startswith("bn"):
                        return "bn"
                    if lang.startswith("en"):
                        return "en"
                    return lang
            except Exception:
                pass
            return "en"

    def translate_text(self, text: str, target_language: str, source_language: str = "auto") -> Optional[str]:
        """Translate text using Sarvam API"""
        try:
            url = f"{self.base_url}/translate"
            payload = {
                "input": text,
                "source_language_code": source_language,
                "target_language_code": Config.SUPPORTED_LANGUAGES.get(target_language, 'en-IN'),
                "speaker_gender": "Male",
                "mode": "formal",
                "model": "mayura:v1"
            }
            
            response = requests.post(url, headers=self.headers, json=payload, timeout=10)
            response.raise_for_status()
            
            result = response.json()
            return result.get('translated_text', text)
            
        except Exception as e:
            print(f"[ERROR] Translation: {e}")
            return text
    
    def speech_to_text(self, audio_file_path: str, language_code: str = "hi-IN") -> Optional[str]:
        """Convert speech to text using Sarvam AI ASR"""
        try:
            print(f"[INFO] Starting STT for: {audio_file_path}")
            
            url = f"{self.base_url}/speech-to-text"
            
            # Read audio file
            with open(audio_file_path, 'rb') as audio_file:
                audio_data = audio_file.read()
            
            print(f"[INFO] Audio file size: {len(audio_data)} bytes")
            
            # Prepare multipart form data
            files = {
                'file': ('audio.wav', audio_data, 'audio/wav')
            }
            
            data = {
                'model': 'saarika:v2',
                'language_code': Config.SUPPORTED_LANGUAGES.get(language_code, 'hi-IN')
            }
            
            headers = {"api-subscription-key": self.api_key}
            
            response = requests.post(url, headers=headers, files=files, data=data, timeout=30)
            response.raise_for_status()
            
            result = response.json()
            transcript = result.get('transcript', '')
            print(f"[INFO] Transcript: {transcript[:100]}...")
            return transcript
            
        except Exception as e:
            print(f"[ERROR] Speech to text: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def text_to_speech(self, text: str, language_code: str = "hi-IN") -> Optional[bytes]:
        """
        Convert text to speech using Sarvam AI TTS. If Sarvam TTS fails, return None
        (caller may use browser TTS as fallback). Optionally fall back to gTTS if installed.
        """
        try:
            print(f"[INFO] Generating TTS for: {text[:80]}...")
            url = f"{self.base_url}/text-to-speech"
            # Use validated speaker and model per Sarvam error message
            payload = {
                "inputs": [text],
                "target_language_code": Config.SUPPORTED_LANGUAGES.get(language_code, 'hi-IN'),
                "speaker": "anushka",             # valid example speaker from your log
                "pitch": 0,
                "pace": 1.0,
                "loudness": 1.0,
                "speech_sample_rate": 16000,
                "model": "bulbul:v2"              # valid model per Sarvam error
            }
            response = requests.post(url, headers=self.headers, json=payload, timeout=30)
            response.raise_for_status()
            result = response.json()
            if 'audios' in result and len(result['audios']) > 0:
                audio_base64 = result['audios'][0]
                return base64.b64decode(audio_base64)
            print("[WARNING] No audio returned from Sarvam TTS")
            return None
        except requests.HTTPError as he:
            print(f"[WARNING] Sarvam TTS HTTP error: {he}. Falling back to gTTS if available.")
            try:
                print("[DEBUG] Response content:", he.response.text if he.response is not None else "no body")
            except Exception:
                pass
            # gTTS fallback (optional)
            try:
                from gtts import gTTS
                tts = gTTS(text, lang='hi' if language_code.startswith('hi') else 'en')
                with tempfile.NamedTemporaryFile(delete=False, suffix='.mp3') as f:
                    tts.write_to_fp(f)
                    f.flush()
                    fpath = f.name
                with open(fpath, 'rb') as f:
                    b = f.read()
                os.unlink(fpath)
                return b
            except Exception:
                return None
        except Exception as e:
            print(f"[ERROR] Text to speech error: {e}")
            import traceback; traceback.print_exc()
            return None
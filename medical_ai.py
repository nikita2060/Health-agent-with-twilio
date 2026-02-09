import re
import traceback
from typing import Optional
from config import Config

# Add Gemini imports
try:
    import google.generativeai as genai  # type: ignore
except Exception:
    genai = None

class MedicalAI:
    """Medical AI consultation system using Google Gemini with local fallback"""
    
    # Valid Gemini 2.0 models (2025)
    MODEL_CANDIDATES = [
        "gemini-2.0-pro",
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite",
        "gemini-2.0-pro-exp",  # Experimental
    ]
    
    def __init__(self):
        # Initialize attributes FIRST
        self.use_remote = False
        self.remote_provider = None
        self.gemini = None
        self.gemini_model = "gemini-2.0-flash"  # Fast, cheap model (2025)
        
        # Try Gemini
        try:
            if getattr(Config, "GEMINI_API_KEY", None) and genai is not None:
                genai.configure(api_key=Config.GEMINI_API_KEY)
                self.gemini = genai
                
                # List available models using new API (2025)
                try:
                    available_models = [m.name for m in genai.list_models() if "generateContent" in m.supported_generation_methods]
                    print(f"[INFO] Available models: {available_models}")
                except Exception as e:
                    print(f"[WARNING] Error listing models: {e}")
                    available_models = []
                
                # prefer model from config; if not available, try to list and pick first valid one
                config_model = getattr(Config, "GEMINI_MODEL", None)
                # Validate that it's a Gemini model (not OpenAI model like gpt-4o-mini)
                if config_model and "gemini" in config_model.lower():
                    # Strip "models/" prefix if present
                    clean_model = config_model.replace("models/", "")
                    if clean_model in self.MODEL_CANDIDATES or clean_model in available_models:
                        self.gemini_model = clean_model
                    else:
                        self.gemini_model = None
                else:
                    self.gemini_model = None
                
                if not self.gemini_model:
                    # Try to find a valid model from available models
                    for candidate in self.MODEL_CANDIDATES:
                        if candidate in available_models:
                            self.gemini_model = candidate
                            print(f"[INFO] Selected available model: {candidate}")
                            break
                
                if not self.gemini_model:
                    # Fall back to default - will try multiple models in generate_medical_response
                    self.gemini_model = "gemini-2.0-flash"
                    print("[WARNING] No valid Gemini model found in Config or available models; using default:", self.gemini_model)
                
                self.use_remote = True
                print("[INFO] Gemini API initialized successfully, model:", self.gemini_model)
            else:
                print("[WARNING] GEMINI_API_KEY not found or google.generativeai not installed; using local fallback")
        except Exception as e:
            print(f"[ERROR] Gemini initialization failed: {e}")
            self.gemini = None
            self.use_remote = False
        
        self.emergency_keywords = [
            'chest pain', 'difficulty breathing', 'unconscious', 'severe bleeding',
            'heart attack', 'stroke', 'poisoning', 'emergency', 'urgent', 'critical',
            'छाती में दर्द', 'सांस लेने में तकलीफ', 'बेहोशी', 'खून बहना',
            'हार्ट अटैक', 'स्ट्रोक', 'जहर', 'इमरजेंसी', 'तुरंत', 'गंभीर',
            'বুকে ব্যথা', 'শ্বাসকষ্ট', 'অচেতন', 'গুরুতর রক্তপাত',
            'হৃদপিণ্ড', 'স্ট্রোক', 'জরুরি'
        ]
    
    def is_emergency(self, query: str) -> bool:
        """Check if query indicates emergency"""
        query_lower = query.lower()
        return any(keyword.lower() in query_lower for keyword in self.emergency_keywords)
    
    def generate_medical_response(self, query: str, language: str = "en") -> str:
        """Generate personalized medical response using Gemini or local fallback"""
        try:
            if not query or not query.strip():
                return self._get_default_message(language)
            
            is_emergency_case = self.is_emergency(query)
            
            # If Gemini available, call it
            if self.use_remote and self.gemini and self.gemini_model:
                # Get language name for the prompt
                language_names = {
                    "en": "English",
                    "hi": "Hindi (हिंदी)",
                    "bn": "Bengali (বাংলা)",
                    "te": "Telugu (తెలుగు)",
                    "ta": "Tamil (தமிழ்)",
                    "mr": "Marathi (मराठी)",
                    "gu": "Gujarati (ગુજરાતી)",
                    "kn": "Kannada (ಕನ್ನಡ)",
                    "ml": "Malayalam (മലയാളം)",
                    "pa": "Punjabi (ਪੰਜਾਬੀ)",
                    "or": "Odia (ଓଡ଼ିଆ)"
                }
                language_name = language_names.get(language, "English")
                
                # Build the system prompt for medical consultation
                system_prompt = f"""You are Dr. Sarvam, a helpful AI medical assistant. 
Provide empathetic, clear, and medically sound guidance. Always remind users that this is not a substitute for professional medical care.
If emergency symptoms are detected, immediately advise seeking emergency medical attention.
Respond in a professional yet warm manner.

IMPORTANT: You MUST respond in {language_name}. Match the language of the user's query."""
                
                # Build the user message
                user_message = f"Patient query: {query}"
                
                # Create the full prompt
                full_prompt = f"{system_prompt}\n\n{user_message}"
                
                # Try multiple model names as fallback (using Gemini 2.0 models)
                model_names_to_try = [self.gemini_model]
                # Add fallback models from MODEL_CANDIDATES if current one doesn't work
                for fallback in self.MODEL_CANDIDATES:
                    if fallback not in model_names_to_try:
                        model_names_to_try.append(fallback)
                
                for model_name_full in model_names_to_try:
                    try:
                        # Strip "models/" prefix if present, as GenerativeModel expects just the model name
                        model_name = model_name_full
                        if model_name.startswith("models/"):
                            model_name = model_name.replace("models/", "")
                        
                        print(f"[INFO] Trying Gemini model {model_name} for query: {query[:80]}...")
                        
                        # Try to create the model and generate content
                        model = self.gemini.GenerativeModel(model_name)
                        
                        # Generate content with configuration
                        resp = model.generate_content(
                            full_prompt,
                            generation_config={
                                "temperature": 0.7,
                                "max_output_tokens": 800,
                            }
                        )
                        
                        # Extract text from response
                        text = resp.text if hasattr(resp, 'text') and resp.text else str(resp)
                        
                        if is_emergency_case and "🚨" not in text and "EMERGENCY" not in text.upper():
                            text = "🚨 EMERGENCY SYMPTOMS DETECTED 🚨\n\n" + text
                        
                        # Update the model name if we successfully used a fallback
                        original_model_clean = self.gemini_model.replace("models/", "") if self.gemini_model else ""
                        if model_name != original_model_clean:
                            print(f"[INFO] Successfully using fallback model: {model_name}")
                            self.gemini_model = model_name_full
                        
                        return text
                    except Exception as e:
                        if model_name_full == model_names_to_try[-1]:  # Last model to try
                            print(f"[ERROR] All Gemini models failed. Last error: {e}")
                            import traceback; traceback.print_exc()
                        else:
                            print(f"[WARNING] Model {model_name_full} failed: {e}, trying next...")
                        continue
                # If all models failed, fall back to local
            
            # Local heuristic fallback (no Gemini API available)
            print(f"[INFO] Using local fallback response")
            return self._generate_local_response(query, language, is_emergency_case)
        
        except Exception as e:
            print(f"[ERROR] Error in generate_medical_response: {e}")
            traceback.print_exc()
            return self._get_error_message(language)
    
    def _generate_local_response(self, query: str, language: str, is_emergency_case: bool) -> str:
        """Simple heuristic-based response generator (fallback when Gemini not available)."""
        q = query.strip()
        
        # Symptom extraction via keyword matching
        symptom_keywords_hi = [
            'दर्द', 'बुखार', 'खांसी', 'सांस', 'सिर', 'मतली', 'उल्टी', 'पेट', 'कमज़ोरी',
            'झुकना', 'जोर', 'खून', 'सूजन', 'दुर्घटना', 'चक्कर', 'थकान'
        ]
        symptom_keywords_en = [
            'pain', 'fever', 'cough', 'breath', 'head', 'nausea', 'vomit', 'stomach',
            'weak', 'bleeding', 'swelling', 'injury', 'dizzy', 'tired', 'fatigue'
        ]
        
        symptoms_found = []
        if language == "hi":
            for k in symptom_keywords_hi:
                if k in q:
                    symptoms_found.append(k)
        else:
            for k in symptom_keywords_en:
                if k in q.lower():
                    symptoms_found.append(k)
        
        # Duration extraction
        duration_match = re.search(
            r'(\d+)\s*(दिन|दिनों|दिन से|हफ्ता|हफ्ते|घंटा|घंटों|week|day|hour|hours)',
            q, re.IGNORECASE
        )
        duration = duration_match.group(0) if duration_match else None
        
        # Build response
        if language == "hi":
            parts = []
            parts.append(f"मैंने आपकी बात समझी: \"{q}\"")
            
            if symptoms_found:
                parts.append(f"आपके लक्षण: {', '.join(symptoms_found)}")
            
            if duration:
                parts.append(f"अवधि: {duration}")
            
            # Follow-up questions
            followups = []
            if not any(w in q for w in ['कहाँ', 'जगह', 'स्थान', 'किस तरफ']):
                followups.append("दर्द किस जगह है?")
            if not any(w in q for w in ['कब से', 'दिन', 'हफ्ते']):
                followups.append("यह कब से हो रहा है?")
            if not any(w in q for w in ['कितना', 'तीव्र', 'हल्का', 'गंभीर']):
                followups.append("समस्या कितनी गंभीर है?")
            
            if followups:
                parts.append("कृपया और बताइए:\n- " + "\n- ".join(followups))
            
            # Advice
            if is_emergency_case:
                parts.append("⚠️ यह आपातकालीन स्थिति प्रतीत होती है। कृपया तुरंत अपने निकटतम अस्पताल के आपातकालीन विभाग में जाएं या 102/108 कॉल करें।")
            else:
                parts.append("सामान्य सुझाव:\n- आराम करें\n- पर्याप्त पानी पिएं\n- यदि लक्षण बिगड़ें तो तुरंत डॉक्टर से मिलें")
            
            parts.append("अधिक जानकारी के लिए कृपया विस्तार से बताएं।")
            return "\n\n".join(parts)
        
        else:  # English
            parts = []
            parts.append(f"I understand you're experiencing: \"{q}\"")
            
            if symptoms_found:
                parts.append(f"Symptoms mentioned: {', '.join(symptoms_found)}")
            
            if duration:
                parts.append(f"Duration: {duration}")
            
            # Follow-up questions
            followups = []
            if not any(w in q.lower() for w in ['where', 'location', 'area']):
                followups.append("Where exactly do you feel this problem?")
            if not any(w in q.lower() for w in ['how long', 'since', 'duration', 'when']):
                followups.append("How long have you had this symptom?")
            if not any(w in q.lower() for w in ['severe', 'mild', 'intensity', 'bad']):
                followups.append("How severe is the pain/discomfort?")
            
            if followups:
                parts.append("Please tell me more:\n- " + "\n- ".join(followups))
            
            # Advice
            if is_emergency_case:
                parts.append("⚠️ This appears to be an emergency. Please immediately go to the nearest emergency room or call emergency services (911/999/112).")
            else:
                parts.append("General advice:\n- Rest well\n- Stay hydrated\n- Monitor your symptoms\n- Seek medical attention if symptoms worsen")
            
            parts.append("Please provide more details for a more accurate assessment.")
            return "\n\n".join(parts)
    
    def _get_default_message(self, language: str) -> str:
        """Default welcome message"""
        messages = {
            "en": "Hello! I'm Dr. Sarvam, your AI medical assistant. Please describe your symptoms or health concerns, and I'll provide personalized guidance.",
            "hi": "नमस्ते! मैं डॉ. सर्वम हूं, आपका AI चिकित्सा सहायक। कृपया अपने लक्षणों या स्वास्थ्य चिंताओं का विस्तार से वर्णन करें।",
            "bn": "নমস্কার! আমি ডাক্তার সর্বম, আপনার AI চিকিৎসা সহায়ক। অনুগ্রহ করে আপনার লক্ষণ বা স্বাস্থ্য সংক্রান্ত উদ্বেগ বর্ণনা করুন।"
        }
        return messages.get(language, messages["en"])
    
    def _get_error_message(self, language: str) -> str:
        """Error message"""
        messages = {
            "en": "I apologize, but I'm having trouble processing your request. Please try again or describe your symptoms in a different way.",
            "hi": "क्षमा करें, मुझे आपके अनुरोध को संसाधित करने में कठिनाई हो रही है। कृपया फिर से कोशिश करें या अपने लक्षणों को अलग तरीके से बताएं।",
            "bn": "ক্ষমা করুন, আমার আপনার অনুরোধ প্রক্রিয়া করতে সমস্যা হচ্ছে। অনুগ্রহ করে আবার চেষ্টা করুন।"
        }
        return messages.get(language, messages["en"])
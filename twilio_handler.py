import os
from twilio.rest import Client
from config import Config

class TwilioHandler:
    def __init__(self):
        self.account_sid = Config.TWILIO_ACCOUNT_SID
        self.auth_token = Config.TWILIO_AUTH_TOKEN
        self.from_number = Config.TWILIO_FROM_NUMBER
        self.client = None
        
        if self.account_sid and self.auth_token:
            try:
                self.client = Client(self.account_sid, self.auth_token)
                print("[INFO] Twilio client initialized successfully")
            except Exception as e:
                print(f"[ERROR] Failed to initialize Twilio client: {e}")
        else:
            print("[WARNING] Twilio credentials not found in environment variables")

    def send_sms(self, to_number: str, body: str) -> bool:
        """Send SMS using Twilio"""
        if not self.client or not self.from_number:
            print("[WARNING] Twilio client not initialized or sender number missing")
            return False
            
        try:
            # Ensure number string is clean or validated if needed (basic check)
            if not to_number:
                return False

            # Twilio needs E.164 format generally, but user input might differ. 
            # We assume user provides a valid number or we might need to prepend +91 etc if strictly India.
            # For now, pass as is.
            
            # Truncate body if too long (Twilio segments messages, but good to be aware)
            # keeping it simple.
            
            message = self.client.messages.create(
                body=body,
                from_=self.from_number,
                to=to_number
            )
            print(f"[INFO] SMS sent successfully. SID: {message.sid}")
            return True
        except Exception as e:
            print(f"[ERROR] Failed to send SMS: {e}")
            return False

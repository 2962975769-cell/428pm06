import random
import string
import re
from datetime import datetime, timedelta
from app import redis_client
from flask import current_app

class VerificationUtil:
    @staticmethod
    def generate_code(length=6) -> str:
        return ''.join(random.choices(string.digits, k=length))
    
    @staticmethod
    def send_sms_code(phone: str, code: str) -> bool:
        print(f"SMS sent to {phone}: Your verification code is {code}")
        return True
    
    @staticmethod
    def save_verification_code(phone: str, code: str):
        key = f"verification:sms:{phone}"
        expires = current_app.config.get('VERIFICATION_CODE_EXPIRES', 300)
        redis_client.setex(key, expires, code)
    
    @staticmethod
    def verify_code(phone: str, code: str) -> bool:
        key = f"verification:sms:{phone}"
        stored_code = redis_client.get(key)
        if stored_code and stored_code.decode() == code:
            redis_client.delete(key)
            return True
        return False
    
    @staticmethod
    def is_valid_phone(phone: str) -> bool:
        pattern = r'^1[3-9]\d{9}$'
        return bool(re.match(pattern, phone))
    
    @staticmethod
    def is_valid_id_card(id_card: str) -> bool:
        if not id_card:
            return False
        if len(id_card) != 18:
            return False
        
        weights = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
        check_codes = ['1', '0', 'X', '9', '8', '7', '6', '5', '4', '3', '2']
        
        try:
            sum_val = sum(int(id_card[i]) * weights[i] for i in range(17))
            check_code = check_codes[sum_val % 11]
            return id_card[17].upper() == check_code
        except:
            return False
    
    @staticmethod
    def is_valid_email(email: str) -> bool:
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return bool(re.match(pattern, email))

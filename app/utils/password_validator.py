import re
from typing import Tuple, List
from flask import current_app

class PasswordValidator:
    @staticmethod
    def validate(password: str) -> Tuple[bool, List[str]]:
        errors = []
        
        min_length = current_app.config.get('PASSWORD_MIN_LENGTH', 8)
        if len(password) < min_length:
            errors.append(f'密码长度至少需要 {min_length} 个字符')
        
        if current_app.config.get('PASSWORD_REQUIRE_UPPERCASE', True):
            if not re.search(r'[A-Z]', password):
                errors.append('密码需要包含至少一个大写字母')
        
        if current_app.config.get('PASSWORD_REQUIRE_LOWERCASE', True):
            if not re.search(r'[a-z]', password):
                errors.append('密码需要包含至少一个小写字母')
        
        if current_app.config.get('PASSWORD_REQUIRE_DIGIT', True):
            if not re.search(r'\d', password):
                errors.append('密码需要包含至少一个数字')
        
        if current_app.config.get('PASSWORD_REQUIRE_SPECIAL', False):
            if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
                errors.append('密码需要包含至少一个特殊字符')
        
        common_passwords = [
            'password', '123456', '123456789', 'qwerty',
            'abc123', 'password1', 'admin', 'letmein',
            'welcome', 'monkey', '12345678', '111111',
            'iloveyou', 'sunshine', 'princess', 'football'
        ]
        
        if password.lower() in common_passwords:
            errors.append('密码过于常见，请使用更安全的密码')
        
        if re.search(r'(.)\1{2,}', password):
            errors.append('密码不能包含3个或以上连续相同的字符')
        
        sequential = [
            'abcdefghijklmnopqrstuvwxyz',
            'zyxwvutsrqponmlkjihgfedcba',
            '0123456789',
            '9876543210',
            'qwertyuiop',
            'asdfghjkl',
            'zxcvbnm'
        ]
        
        for seq in sequential:
            for i in range(len(seq) - 2):
                if seq[i:i+3] in password.lower():
                    errors.append('密码不能包含3个或以上连续顺序的字符')
                    break
        
        return len(errors) == 0, errors
    
    @staticmethod
    def get_strength(password: str) -> Tuple[str, int]:
        score = 0
        
        if len(password) >= 8:
            score += 1
        if len(password) >= 12:
            score += 1
        
        if re.search(r'[A-Z]', password):
            score += 1
        if re.search(r'[a-z]', password):
            score += 1
        if re.search(r'\d', password):
            score += 1
        if re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            score += 1
        
        if score <= 2:
            return 'weak', score
        elif score <= 4:
            return 'medium', score
        else:
            return 'strong', score
    
    @staticmethod
    def generate_strong_password(length: int = 16) -> str:
        import secrets
        import string
        
        uppercase = string.ascii_uppercase
        lowercase = string.ascii_lowercase
        digits = string.digits
        special = '!@#$%^&*'
        
        all_chars = uppercase + lowercase + digits + special
        
        password = [
            secrets.choice(uppercase),
            secrets.choice(lowercase),
            secrets.choice(digits),
            secrets.choice(special)
        ]
        
        for _ in range(length - 4):
            password.append(secrets.choice(all_chars))
        
        secrets.SystemRandom().shuffle(password)
        
        return ''.join(password)

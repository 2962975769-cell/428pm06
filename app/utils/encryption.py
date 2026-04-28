import base64
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend
import os
from flask import current_app

class EncryptionUtil:
    _fernet = None
    
    @classmethod
    def _get_fernet(cls):
        if cls._fernet is None:
            password = current_app.config.get('ENCRYPTION_KEY', 'default-encryption-key')
            salt = os.urandom(16)
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                iterations=100000,
                backend=default_backend()
            )
            key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
            cls._fernet = Fernet(key)
        return cls._fernet
    
    @staticmethod
    def encrypt(data: str) -> str:
        if not data:
            return data
        fernet = EncryptionUtil._get_fernet()
        encrypted = fernet.encrypt(data.encode())
        return base64.urlsafe_b64encode(encrypted).decode()
    
    @staticmethod
    def decrypt(encrypted_data: str) -> str:
        if not encrypted_data:
            return encrypted_data
        try:
            fernet = EncryptionUtil._get_fernet()
            decoded = base64.urlsafe_b64decode(encrypted_data.encode())
            decrypted = fernet.decrypt(decoded)
            return decrypted.decode()
        except Exception:
            return encrypted_data
    
    @staticmethod
    def mask_id_card(id_card: str) -> str:
        if not id_card or len(id_card) < 8:
            return id_card
        return id_card[:6] + '*' * 8 + id_card[-4:]
    
    @staticmethod
    def mask_phone(phone: str) -> str:
        if not phone or len(phone) < 7:
            return phone
        return phone[:3] + '*' * 4 + phone[-4:]
    
    @staticmethod
    def hash_data(data: str) -> str:
        import hashlib
        return hashlib.sha256(data.encode()).hexdigest()

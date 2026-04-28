import base64
import hashlib
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend
import os
from flask import current_app

FIXED_SALT = b'\x8a\xf3\xd2\x9b\x1c\x7e\x4f\x2a\x9d\x5c\x8b\x3e\x7f\x1a\x6d\x0e'

class EncryptionUtil:
    _fernet = None
    _key = None
    
    @classmethod
    def _derive_key(cls, password: str) -> bytes:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=FIXED_SALT,
            iterations=100000,
            backend=default_backend()
        )
        return base64.urlsafe_b64encode(kdf.derive(password.encode()))
    
    @classmethod
    def _get_fernet(cls):
        if cls._fernet is None:
            encryption_key = current_app.config.get('ENCRYPTION_KEY')
            if not encryption_key:
                raise ValueError("ENCRYPTION_KEY is not configured. Please set it in environment variables.")
            
            if len(encryption_key) < 16:
                raise ValueError("ENCRYPTION_KEY must be at least 16 characters long.")
            
            key = cls._derive_key(encryption_key)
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
        except Exception as e:
            raise ValueError(f"Decryption failed: {str(e)}")
    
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
        return hashlib.sha256(data.encode()).hexdigest()
    
    @staticmethod
    def hash_password(password: str) -> str:
        salt = os.urandom(32)
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
            backend=default_backend()
        )
        key = kdf.derive(password.encode())
        return base64.urlsafe_b64encode(salt + key).decode()
    
    @staticmethod
    def verify_password(password: str, stored_hash: str) -> bool:
        try:
            decoded = base64.urlsafe_b64decode(stored_hash.encode())
            salt = decoded[:32]
            stored_key = decoded[32:]
            
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                iterations=100000,
                backend=default_backend()
            )
            derived_key = kdf.derive(password.encode())
            
            return derived_key == stored_key
        except Exception:
            return False

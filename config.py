import os
import secrets
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

def get_required_env(key: str) -> str:
    value = os.environ.get(key)
    if not value:
        raise ValueError(f"Required environment variable {key} is not set. "
                        f"Please set it in your .env file or environment variables.")
    return value

def get_env_with_default(key: str, default: str) -> str:
    return os.environ.get(key) or default

class Config:
    SECRET_KEY = get_required_env('SECRET_KEY')
    
    SQLALCHEMY_DATABASE_URI = get_required_env('DATABASE_URL')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ECHO = False
    
    JWT_SECRET_KEY = get_required_env('JWT_SECRET_KEY')
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=1)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=7)
    JWT_ERROR_MESSAGE_KEY = 'error'
    
    REDIS_URL = get_required_env('REDIS_URL')
    
    MAIL_SERVER = get_env_with_default('MAIL_SERVER', 'smtp.qq.com')
    MAIL_PORT = int(get_env_with_default('MAIL_PORT', '587'))
    MAIL_USE_TLS = True
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'mp4', 'webm'}
    
    WECHAT_APPID = os.environ.get('WECHAT_APPID')
    WECHAT_SECRET = os.environ.get('WECHAT_SECRET')
    WECHAT_MCH_ID = os.environ.get('WECHAT_MCH_ID')
    WECHAT_API_KEY = os.environ.get('WECHAT_API_KEY')
    WECHAT_CERT_PATH = os.environ.get('WECHAT_CERT_PATH')
    WECHAT_KEY_PATH = os.environ.get('WECHAT_KEY_PATH')
    
    ALIYUN_ACCESS_KEY = os.environ.get('ALIYUN_ACCESS_KEY')
    ALIYUN_ACCESS_SECRET = os.environ.get('ALIYUN_ACCESS_SECRET')
    
    ENCRYPTION_KEY = get_required_env('ENCRYPTION_KEY')
    
    VERIFICATION_CODE_EXPIRES = 300
    VERIFICATION_CODE_MAX_ATTEMPTS = 5
    
    CONTRACT_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), 'templates', 'contracts')
    
    MAP_API_KEY = os.environ.get('MAP_API_KEY')
    
    AI_API_KEY = os.environ.get('AI_API_KEY')
    
    PAYMENT_CALLBACK_URL = os.environ.get('PAYMENT_CALLBACK_URL')
    
    RATE_LIMIT_PER_MINUTE = 60
    RATE_LIMIT_PER_HOUR = 1000
    RATE_LIMIT_LOGIN_PER_IP = 5
    RATE_LIMIT_SMS_PER_PHONE = 3
    
    SESSION_EXPIRE_SECONDS = 86400
    
    PASSWORD_MIN_LENGTH = 8
    PASSWORD_REQUIRE_UPPERCASE = True
    PASSWORD_REQUIRE_LOWERCASE = True
    PASSWORD_REQUIRE_DIGIT = True
    PASSWORD_REQUIRE_SPECIAL = False
    
    def validate(self) -> list:
        errors = []
        
        if len(self.SECRET_KEY) < 32:
            errors.append("SECRET_KEY should be at least 32 characters long for security")
        
        if len(self.JWT_SECRET_KEY) < 32:
            errors.append("JWT_SECRET_KEY should be at least 32 characters long")
        
        if len(self.ENCRYPTION_KEY) < 16:
            errors.append("ENCRYPTION_KEY should be at least 16 characters long")
        
        if self.SQLALCHEMY_DATABASE_URI and 'password' in self.SQLALCHEMY_DATABASE_URI.lower():
            pass
        
        return errors

class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_ECHO = True
    
    @classmethod
    def validate(self) -> list:
        errors = super().validate()
        
        if not self.WECHAT_APPID or not self.WECHAT_SECRET:
            errors.append("WeChat credentials not configured. Some features may not work.")
        
        if not self.MAP_API_KEY:
            errors.append("Map API key not configured. Map features may not work.")
        
        return errors

class ProductionConfig(Config):
    DEBUG = False
    SQLALCHEMY_ECHO = False
    
    @classmethod
    def validate(self) -> list:
        errors = super().validate()
        
        if not self.WECHAT_APPID or not self.WECHAT_SECRET:
            errors.append("WeChat credentials are required in production")
        
        if not self.WECHAT_MCH_ID or not self.WECHAT_API_KEY:
            errors.append("WeChat payment credentials are required in production")
        
        if not self.MAP_API_KEY:
            errors.append("Map API key is required in production")
        
        if not self.PAYMENT_CALLBACK_URL:
            errors.append("Payment callback URL is required in production")
        
        return errors

class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SECRET_KEY = 'test-secret-key-for-testing-only'
    JWT_SECRET_KEY = 'test-jwt-secret-key-for-testing-only'
    ENCRYPTION_KEY = 'test-encryption-key-16chars'
    REDIS_URL = 'redis://localhost:6379/1'

def validate_config(config_class):
    errors = config_class.validate()
    if errors:
        for error in errors:
            print(f"[CONFIG WARNING] {error}")
    return errors

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}

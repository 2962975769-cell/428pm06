import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'rental-secret-key-2026'
    
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'mysql+pymysql://root:password@localhost/rental_app'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ECHO = False
    
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY') or 'jwt-rental-secret-2026'
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=24)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=30)
    
    REDIS_URL = os.environ.get('REDIS_URL') or 'redis://localhost:6379/0'
    
    MAIL_SERVER = os.environ.get('MAIL_SERVER') or 'smtp.qq.com'
    MAIL_PORT = int(os.environ.get('MAIL_PORT') or 587)
    MAIL_USE_TLS = True
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'mp4', 'webm'}
    
    WECHAT_APPID = os.environ.get('WECHAT_APPID') or 'your-appid'
    WECHAT_SECRET = os.environ.get('WECHAT_SECRET') or 'your-secret'
    
    ALIYUN_ACCESS_KEY = os.environ.get('ALIYUN_ACCESS_KEY')
    ALIYUN_ACCESS_SECRET = os.environ.get('ALIYUN_ACCESS_SECRET')
    
    ENCRYPTION_KEY = os.environ.get('ENCRYPTION_KEY') or 'encryption-key-32chars!'
    
    VERIFICATION_CODE_EXPIRES = 300
    
    CONTRACT_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), 'templates', 'contracts')
    
    MAP_API_KEY = os.environ.get('MAP_API_KEY') or 'your-map-api-key'
    
    AI_API_KEY = os.environ.get('AI_API_KEY') or 'your-ai-api-key'
    
    PAYMENT_CALLBACK_URL = os.environ.get('PAYMENT_CALLBACK_URL') or 'http://localhost:5000/api/payment/callback'

class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_ECHO = True

class ProductionConfig(Config):
    DEBUG = False
    SQLALCHEMY_ECHO = False

class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}

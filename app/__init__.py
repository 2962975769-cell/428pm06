from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager
from flask_cors import CORS
from flask_socketio import SocketIO
from flask_mail import Mail
from redis import Redis
from config import config

db = SQLAlchemy()
jwt = JWTManager()
cors = CORS()
socketio = SocketIO()
mail = Mail()
redis_client = None

def create_app(config_name='default'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    
    db.init_app(app)
    jwt.init_app(app)
    cors.init_app(app, supports_credentials=True)
    socketio.init_app(app, cors_allowed_origins="*", async_mode='eventlet')
    mail.init_app(app)
    
    global redis_client
    redis_client = Redis.from_url(app.config['REDIS_URL'])
    
    @jwt.token_in_blocklist_loader
    def check_if_token_in_blocklist(jwt_header, jwt_payload):
        from app.utils.jwt_blacklist import TokenBlacklist
        jti = jwt_payload.get('jti')
        user_id = jwt_payload.get('sub')
        if jti and TokenBlacklist.is_blacklisted(jti):
            return True
        if user_id and TokenBlacklist.is_user_tokens_revoked(user_id):
            return True
        return False
    
    from app.routes.auth import auth_bp
    from app.routes.user import user_bp
    from app.routes.house import house_bp
    from app.routes.rental import rental_bp
    from app.routes.community import community_bp
    from app.routes.intelligent import intelligent_bp
    from app.routes.security import security_bp
    from app.routes.payment import payment_bp
    
    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(user_bp, url_prefix='/api/user')
    app.register_blueprint(house_bp, url_prefix='/api/house')
    app.register_blueprint(rental_bp, url_prefix='/api/rental')
    app.register_blueprint(community_bp, url_prefix='/api/community')
    app.register_blueprint(intelligent_bp, url_prefix='/api/intelligent')
    app.register_blueprint(security_bp, url_prefix='/api/security')
    app.register_blueprint(payment_bp, url_prefix='/api/payment')
    
    @app.route('/')
    def index():
        return {'message': 'Rental App API', 'version': '1.0.0'}
    
    @app.errorhandler(404)
    def not_found(error):
        return {'error': 'Not found'}, 404
    
    @app.errorhandler(500)
    def internal_error(error):
        return {'error': 'Internal server error'}, 500
    
    with app.app_context():
        db.create_all()
    
    return app

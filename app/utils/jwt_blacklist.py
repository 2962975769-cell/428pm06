from datetime import datetime
from functools import wraps
from flask import request, jsonify
from flask_jwt_extended import get_jwt, get_jwt_identity, verify_jwt_in_request
from app import db, redis_client
from app.models import BlacklistedToken, User
from typing import Optional

class TokenBlacklist:
    @staticmethod
    def is_blacklisted(jti: str) -> bool:
        cache_key = f"blacklisted:token:{jti}"
        cached = redis_client.get(cache_key)
        if cached:
            return True
        
        token = BlacklistedToken.query.filter_by(jti=jti).first()
        if token:
            redis_client.setex(cache_key, 86400, '1')
            return True
        
        return False
    
    @staticmethod
    def blacklist_token(jti: str, user_id: int, token_type: str, expires_at: datetime) -> BlacklistedToken:
        token = BlacklistedToken(
            jti=jti,
            user_id=user_id,
            token_type=token_type,
            expires_at=expires_at
        )
        
        db.session.add(token)
        db.session.commit()
        
        cache_key = f"blacklisted:token:{jti}"
        ttl = int((expires_at - datetime.utcnow()).total_seconds())
        if ttl > 0:
            redis_client.setex(cache_key, ttl, '1')
        
        return token
    
    @staticmethod
    def revoke_all_user_tokens(user_id: int) -> int:
        tokens = BlacklistedToken.query.filter_by(user_id=user_id).all()
        
        for token in tokens:
            cache_key = f"blacklisted:token:{token.jti}"
            redis_client.delete(cache_key)
        
        count = BlacklistedToken.query.filter_by(user_id=user_id).delete()
        db.session.commit()
        
        user_cache_key = f"user:token_revoked:{user_id}"
        redis_client.setex(user_cache_key, 86400, '1')
        
        return count
    
    @staticmethod
    def is_user_tokens_revoked(user_id: int) -> bool:
        cache_key = f"user:token_revoked:{user_id}"
        return redis_client.exists(cache_key) > 0
    
    @staticmethod
    def cleanup_expired_tokens() -> int:
        expired = BlacklistedToken.query.filter(
            BlacklistedToken.expires_at < datetime.utcnow()
        ).all()
        
        for token in expired:
            cache_key = f"blacklisted:token:{token.jti}"
            redis_client.delete(cache_key)
        
        count = BlacklistedToken.query.filter(
            BlacklistedToken.expires_at < datetime.utcnow()
        ).delete()
        
        db.session.commit()
        
        return count

def check_token_blacklist(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            verify_jwt_in_request()
        except Exception:
            return jsonify({'error': 'Invalid or missing token'}), 401
        
        jwt_data = get_jwt()
        jti = jwt_data.get('jti')
        user_id = get_jwt_identity()
        
        if jti and TokenBlacklist.is_blacklisted(jti):
            return jsonify({'error': 'Token has been revoked'}), 401
        
        if TokenBlacklist.is_user_tokens_revoked(user_id):
            return jsonify({'error': 'All tokens for this user have been revoked'}), 401
        
        return f(*args, **kwargs)
    
    return decorated_function

def jwt_required_with_blacklist():
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            try:
                verify_jwt_in_request()
            except Exception:
                return jsonify({'error': 'Invalid or missing token'}), 401
            
            jwt_data = get_jwt()
            jti = jwt_data.get('jti')
            user_id = get_jwt_identity()
            
            if jti and TokenBlacklist.is_blacklisted(jti):
                return jsonify({'error': 'Token has been revoked'}), 401
            
            if TokenBlacklist.is_user_tokens_revoked(user_id):
                return jsonify({'error': 'All tokens for this user have been revoked'}), 401
            
            return f(*args, **kwargs)
        
        return decorated_function
    
    return decorator

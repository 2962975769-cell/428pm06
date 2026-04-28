from functools import wraps
from flask import request, jsonify, current_app
from app import redis_client
import time
from datetime import datetime, timedelta

class RateLimiter:
    @staticmethod
    def get_identifier():
        if request.headers.getlist("X-Forwarded-For"):
            ip = request.headers.getlist("X-Forwarded-For")[0].split(',')[0].strip()
        else:
            ip = request.remote_addr or '127.0.0.1'
        return ip
    
    @staticmethod
    def check_limit(key: str, limit: int, window_seconds: int) -> tuple:
        current = int(time.time())
        window_start = current - window_seconds
        
        key = f"ratelimit:{key}"
        
        pipe = redis_client.pipeline()
        pipe.zremrangebyscore(key, 0, window_start)
        pipe.zcard(key)
        pipe.zadd(key, {current: current})
        pipe.expire(key, window_seconds + 1)
        results = pipe.execute()
        
        current_count = results[1]
        
        remaining = max(0, limit - current_count - 1)
        reset = window_start + window_seconds
        
        return remaining, reset, limit
    
    @staticmethod
    def is_limited(key: str, limit: int, window_seconds: int) -> bool:
        remaining, _, _ = RateLimiter.check_limit(key, limit, window_seconds)
        return remaining <= 0

def rate_limit(limit: int = 60, window_seconds: int = 60, key_prefix: str = ''):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            identifier = RateLimiter.get_identifier()
            key = f"{key_prefix}:{identifier}" if key_prefix else identifier
            
            remaining, reset, limit_total = RateLimiter.check_limit(key, limit, window_seconds)
            
            response = jsonify({'error': 'Too many requests. Please try again later.'})
            response.status_code = 429
            response.headers['X-RateLimit-Limit'] = str(limit_total)
            response.headers['X-RateLimit-Remaining'] = str(remaining)
            response.headers['X-RateLimit-Reset'] = str(reset)
            
            if remaining <= 0:
                return response
            
            result = f(*args, **kwargs)
            
            if hasattr(result, 'headers'):
                result.headers['X-RateLimit-Limit'] = str(limit_total)
                result.headers['X-RateLimit-Remaining'] = str(remaining)
                result.headers['X-RateLimit-Reset'] = str(reset)
            
            return result
        return decorated_function
    return decorator

def login_rate_limit(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        data = request.get_json() or {}
        phone = data.get('phone', '')
        identifier = f"login:{phone}"
        
        limit = current_app.config.get('RATE_LIMIT_LOGIN_PER_IP', 5)
        window_seconds = 300
        
        remaining, reset, limit_total = RateLimiter.check_limit(identifier, limit, window_seconds)
        
        if remaining <= 0:
            retry_after = reset - int(time.time())
            response = jsonify({
                'error': f'Too many login attempts. Please try again in {retry_after} seconds.'
            })
            response.status_code = 429
            response.headers['Retry-After'] = str(retry_after)
            return response
        
        return f(*args, **kwargs)
    return decorated_function

def sms_rate_limit(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        data = request.get_json() or {}
        phone = data.get('phone', '')
        
        if not phone:
            return jsonify({'error': 'Phone number is required'}), 400
        
        identifier = f"sms:{phone}"
        
        limit = current_app.config.get('RATE_LIMIT_SMS_PER_PHONE', 3)
        window_seconds = 3600
        
        remaining, reset, limit_total = RateLimiter.check_limit(identifier, limit, window_seconds)
        
        if remaining <= 0:
            retry_after = reset - int(time.time())
            response = jsonify({
                'error': f'Too many SMS requests. Please try again in {retry_after} seconds.'
            })
            response.status_code = 429
            response.headers['Retry-After'] = str(retry_after)
            return response
        
        return f(*args, **kwargs)
    return decorated_function

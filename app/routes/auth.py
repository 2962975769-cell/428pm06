from flask import Blueprint, request, jsonify
from flask_jwt_extended import (
    create_access_token, create_refresh_token, 
    jwt_required, get_jwt_identity, get_jwt
)
from datetime import datetime, timedelta
from app import db
from app.models import User, UserRole, VerificationStatus, BlacklistedToken
from app.utils.verification import VerificationUtil
from app.utils.encryption import EncryptionUtil
from app.utils.rate_limit import rate_limit, login_rate_limit, sms_rate_limit
from app.utils.password_validator import PasswordValidator
from app.utils.jwt_blacklist import TokenBlacklist, jwt_required_with_blacklist
import requests

auth_bp = Blueprint('auth', __name__)

MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_DURATION_MINUTES = 15

@auth_bp.route('/register', methods=['POST'])
@rate_limit(limit=10, window_seconds=60, key_prefix='register')
def register():
    data = request.get_json()
    
    phone = data.get('phone')
    password = data.get('password')
    code = data.get('code')
    role = data.get('role', 'tenant')
    
    if not all([phone, password, code]):
        return jsonify({'error': '缺少必要参数'}), 400
    
    if not VerificationUtil.is_valid_phone(phone):
        return jsonify({'error': '手机号格式不正确'}), 400
    
    is_valid, errors = PasswordValidator.validate(password)
    if not is_valid:
        return jsonify({'error': '密码不符合要求', 'details': errors}), 400
    
    if not VerificationUtil.verify_code(phone, code):
        return jsonify({'error': '验证码错误或已过期'}), 400
    
    if User.query.filter_by(phone=phone).first():
        return jsonify({'error': '手机号已注册'}), 400
    
    try:
        user_role = UserRole[role.upper()] if role.upper() in UserRole.__members__ else UserRole.TENANT
    except:
        user_role = UserRole.TENANT
    
    user = User(
        phone=phone,
        role=user_role,
        nickname=f"用户{phone[-4:]}"
    )
    user.set_password(password)
    
    db.session.add(user)
    db.session.commit()
    
    access_token = create_access_token(identity=user.id)
    refresh_token = create_refresh_token(identity=user.id)
    
    user_dict = user.to_dict()
    user_dict.pop('phone', None)
    
    return jsonify({
        'message': '注册成功',
        'access_token': access_token,
        'refresh_token': refresh_token,
        'user': user_dict
    }), 201

@auth_bp.route('/login', methods=['POST'])
@login_rate_limit
def login():
    data = request.get_json()
    
    phone = data.get('phone')
    password = data.get('password')
    code = data.get('code')
    
    if not phone:
        return jsonify({'error': '请输入手机号'}), 400
    
    user = User.query.filter_by(phone=phone).first()
    
    if user and user.is_locked():
        remaining = int((user.locked_until - datetime.utcnow()).total_seconds() / 60) + 1
        return jsonify({
            'error': f'账户已被临时锁定，请在 {remaining} 分钟后重试'
        }), 423
    
    if code:
        if not VerificationUtil.verify_code(phone, code):
            if user:
                _record_failed_login(user)
            return jsonify({'error': '验证码错误或已过期'}), 400
        
        if not user:
            user = User(
                phone=phone,
                nickname=f"用户{phone[-4:]}"
            )
            user.set_password('default_password_change_later')
            db.session.add(user)
            db.session.commit()
    else:
        if not user or not user.check_password(password):
            if user:
                _record_failed_login(user)
            return jsonify({'error': '手机号或密码错误'}), 401
    
    user.login_attempts = 0
    user.locked_until = None
    user.last_login = datetime.utcnow()
    db.session.commit()
    
    access_token = create_access_token(identity=user.id)
    refresh_token = create_refresh_token(identity=user.id)
    
    user_dict = user.to_dict()
    user_dict.pop('phone', None)
    
    return jsonify({
        'message': '登录成功',
        'access_token': access_token,
        'refresh_token': refresh_token,
        'user': user_dict
    }), 200

def _record_failed_login(user: User):
    user.login_attempts = (user.login_attempts or 0) + 1
    user.last_failed_login = datetime.utcnow()
    
    if user.login_attempts >= MAX_LOGIN_ATTEMPTS:
        user.locked_until = datetime.utcnow() + timedelta(minutes=LOCKOUT_DURATION_MINUTES)
    
    db.session.commit()

@auth_bp.route('/wechat-login', methods=['POST'])
@rate_limit(limit=20, window_seconds=60, key_prefix='wechat_login')
def wechat_login():
    data = request.get_json()
    code = data.get('code')
    
    if not code:
        return jsonify({'error': '缺少微信授权码'}), 400
    
    from flask import current_app
    appid = current_app.config.get('WECHAT_APPID')
    secret = current_app.config.get('WECHAT_SECRET')
    
    if not appid or not secret:
        return jsonify({'error': '微信登录服务未配置'}), 503
    
    url = f"https://api.weixin.qq.com/sns/jscode2session?appid={appid}&secret={secret}&js_code={code}&grant_type=authorization_code"
    
    try:
        response = requests.get(url, timeout=10)
        result = response.json()
        
        if 'errcode' in result and result.get('errcode') != 0:
            return jsonify({'error': result.get('errmsg', '微信登录失败')}), 400
        
        openid = result.get('openid')
        if not openid:
            return jsonify({'error': '微信登录失败，无法获取用户标识'}), 500
        
        user = User.query.filter_by(openid=openid).first()
        
        if not user:
            user = User(
                openid=openid,
                nickname=f"微信用户{openid[-6:]}"
            )
            user.set_password('wechat_user_no_password')
            db.session.add(user)
            db.session.commit()
        
        user.last_login = datetime.utcnow()
        db.session.commit()
        
        access_token = create_access_token(identity=user.id)
        refresh_token = create_refresh_token(identity=user.id)
        
        user_dict = user.to_dict()
        
        return jsonify({
            'message': '微信登录成功',
            'access_token': access_token,
            'refresh_token': refresh_token,
            'user': user_dict
        }), 200
        
    except requests.exceptions.RequestException as e:
        return jsonify({'error': f'微信登录请求失败: {str(e)}'}), 503
    except Exception as e:
        return jsonify({'error': f'微信登录失败: {str(e)}'}), 500

@auth_bp.route('/send-code', methods=['POST'])
@sms_rate_limit
def send_code():
    data = request.get_json()
    phone = data.get('phone')
    
    if not phone or not VerificationUtil.is_valid_phone(phone):
        return jsonify({'error': '手机号格式不正确'}), 400
    
    code = VerificationUtil.generate_code(6)
    VerificationUtil.save_verification_code(phone, code)
    
    send_success = VerificationUtil.send_sms_code(phone, code)
    
    if send_success:
        return jsonify({
            'message': '验证码已发送'
        }), 200
    else:
        from flask import current_app
        current_app.logger.warning(f"SMS sending failed for phone: {phone[:3]}****{phone[-4:]}, code saved to Redis for 5 minutes")
        return jsonify({
            'message': '验证码发送中，请稍后'
        }), 200

@auth_bp.route('/logout', methods=['POST'])
@jwt_required()
def logout():
    try:
        jwt_data = get_jwt()
        jti = jwt_data.get('jti')
        user_id = get_jwt_identity()
        exp = jwt_data.get('exp')
        
        if jti and exp:
            expires_at = datetime.fromtimestamp(exp)
            TokenBlacklist.blacklist_token(jti, user_id, 'access', expires_at)
        
        return jsonify({'message': '已登出'}), 200
    except Exception as e:
        return jsonify({'error': f'登出失败: {str(e)}'}), 500

@auth_bp.route('/logout-all', methods=['POST'])
@jwt_required()
def logout_all_devices():
    try:
        user_id = get_jwt_identity()
        count = TokenBlacklist.revoke_all_user_tokens(user_id)
        
        return jsonify({
            'message': f'已撤销所有设备的登录令牌，共 {count} 个'
        }), 200
    except Exception as e:
        return jsonify({'error': f'操作失败: {str(e)}'}), 500

@auth_bp.route('/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():
    identity = get_jwt_identity()
    
    jwt_data = get_jwt()
    jti = jwt_data.get('jti')
    exp = jwt_data.get('exp')
    
    if jti and exp:
        expires_at = datetime.fromtimestamp(exp)
        TokenBlacklist.blacklist_token(jti, identity, 'refresh', expires_at)
    
    access_token = create_access_token(identity=identity)
    
    return jsonify({
        'access_token': access_token
    }), 200

@auth_bp.route('/change-password', methods=['POST'])
@jwt_required_with_blacklist()
def change_password():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    old_password = data.get('old_password')
    new_password = data.get('new_password')
    
    if not all([old_password, new_password]):
        return jsonify({'error': '缺少必要参数'}), 400
    
    if not user.check_password(old_password):
        return jsonify({'error': '原密码错误'}), 400
    
    is_valid, errors = PasswordValidator.validate(new_password)
    if not is_valid:
        return jsonify({'error': '新密码不符合要求', 'details': errors}), 400
    
    user.set_password(new_password)
    db.session.commit()
    
    TokenBlacklist.revoke_all_user_tokens(user_id)
    
    return jsonify({'message': '密码修改成功，请重新登录'}), 200

@auth_bp.route('/reset-password', methods=['POST'])
@rate_limit(limit=5, window_seconds=300, key_prefix='reset_password')
def reset_password():
    data = request.get_json()
    phone = data.get('phone')
    code = data.get('code')
    new_password = data.get('new_password')
    
    if not all([phone, code, new_password]):
        return jsonify({'error': '缺少必要参数'}), 400
    
    if not VerificationUtil.verify_code(phone, code):
        return jsonify({'error': '验证码错误或已过期'}), 400
    
    is_valid, errors = PasswordValidator.validate(new_password)
    if not is_valid:
        return jsonify({'error': '新密码不符合要求', 'details': errors}), 400
    
    user = User.query.filter_by(phone=phone).first()
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    user.set_password(new_password)
    db.session.commit()
    
    TokenBlacklist.revoke_all_user_tokens(user.id)
    
    return jsonify({'message': '密码重置成功'}), 200

@auth_bp.route('/password-strength', methods=['POST'])
def check_password_strength():
    data = request.get_json()
    password = data.get('password', '')
    
    if not password:
        return jsonify({'error': '请提供密码'}), 400
    
    is_valid, errors = PasswordValidator.validate(password)
    strength, score = PasswordValidator.get_strength(password)
    
    return jsonify({
        'valid': is_valid,
        'errors': errors,
        'strength': strength,
        'score': score,
        'min_length': 8,
        'requirements': {
            'uppercase': '需要包含大写字母',
            'lowercase': '需要包含小写字母',
            'digit': '需要包含数字',
            'special': '需要包含特殊字符'
        }
    }), 200

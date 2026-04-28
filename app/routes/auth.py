from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, create_refresh_token, jwt_required, get_jwt_identity
from datetime import datetime
from app import db
from app.models import User, UserRole, VerificationStatus
from app.utils.verification import VerificationUtil
from app.utils.encryption import EncryptionUtil
import requests

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/register', methods=['POST'])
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
    
    return jsonify({
        'message': '注册成功',
        'access_token': access_token,
        'refresh_token': refresh_token,
        'user': user.to_dict()
    }), 201

@auth_bp.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    
    phone = data.get('phone')
    password = data.get('password')
    code = data.get('code')
    
    if not phone:
        return jsonify({'error': '请输入手机号'}), 400
    
    user = User.query.filter_by(phone=phone).first()
    
    if code:
        if not VerificationUtil.verify_code(phone, code):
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
            return jsonify({'error': '手机号或密码错误'}), 401
    
    user.last_login = datetime.utcnow()
    db.session.commit()
    
    access_token = create_access_token(identity=user.id)
    refresh_token = create_refresh_token(identity=user.id)
    
    return jsonify({
        'message': '登录成功',
        'access_token': access_token,
        'refresh_token': refresh_token,
        'user': user.to_dict()
    }), 200

@auth_bp.route('/wechat-login', methods=['POST'])
def wechat_login():
    data = request.get_json()
    code = data.get('code')
    
    if not code:
        return jsonify({'error': '缺少微信授权码'}), 400
    
    from flask import current_app
    appid = current_app.config.get('WECHAT_APPID')
    secret = current_app.config.get('WECHAT_SECRET')
    
    url = f"https://api.weixin.qq.com/sns/jscode2session?appid={appid}&secret={secret}&js_code={code}&grant_type=authorization_code"
    
    try:
        response = requests.get(url, timeout=10)
        result = response.json()
        
        if 'errcode' in result:
            return jsonify({'error': result.get('errmsg', '微信登录失败')}), 400
        
        openid = result.get('openid')
        session_key = result.get('session_key')
        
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
        
        return jsonify({
            'message': '微信登录成功',
            'access_token': access_token,
            'refresh_token': refresh_token,
            'user': user.to_dict()
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'微信登录失败: {str(e)}'}), 500

@auth_bp.route('/send-code', methods=['POST'])
def send_code():
    data = request.get_json()
    phone = data.get('phone')
    
    if not phone or not VerificationUtil.is_valid_phone(phone):
        return jsonify({'error': '手机号格式不正确'}), 400
    
    code = VerificationUtil.generate_code(6)
    VerificationUtil.save_verification_code(phone, code)
    VerificationUtil.send_sms_code(phone, code)
    
    return jsonify({
        'message': '验证码已发送',
        'debug_code': code
    }), 200

@auth_bp.route('/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():
    identity = get_jwt_identity()
    access_token = create_access_token(identity=identity)
    
    return jsonify({
        'access_token': access_token
    }), 200

@auth_bp.route('/change-password', methods=['POST'])
@jwt_required()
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
    
    user.set_password(new_password)
    db.session.commit()
    
    return jsonify({'message': '密码修改成功'}), 200

@auth_bp.route('/reset-password', methods=['POST'])
def reset_password():
    data = request.get_json()
    phone = data.get('phone')
    code = data.get('code')
    new_password = data.get('new_password')
    
    if not all([phone, code, new_password]):
        return jsonify({'error': '缺少必要参数'}), 400
    
    if not VerificationUtil.verify_code(phone, code):
        return jsonify({'error': '验证码错误或已过期'}), 400
    
    user = User.query.filter_by(phone=phone).first()
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    user.set_password(new_password)
    db.session.commit()
    
    return jsonify({'message': '密码重置成功'}), 200

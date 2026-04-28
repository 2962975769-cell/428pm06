from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime
from app import db
from app.models import User, UserRole, VerificationStatus, House, Favorite
from app.utils.encryption import EncryptionUtil
from app.utils.file_upload import FileUploadUtil
from app.utils.verification import VerificationUtil
import json

user_bp = Blueprint('user', __name__)

@user_bp.route('/profile', methods=['GET'])
@jwt_required()
def get_profile():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    user_dict = user.to_dict()
    
    if user.real_name:
        user_dict['real_name'] = EncryptionUtil.mask_id_card(user.real_name)
    if user.id_card:
        user_dict['id_card'] = EncryptionUtil.mask_id_card(user.id_card)
    
    return jsonify({'user': user_dict}), 200

@user_bp.route('/profile', methods=['PUT'])
@jwt_required()
def update_profile():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    
    allowed_fields = ['nickname', 'email']
    for field in allowed_fields:
        if field in data:
            if field == 'email' and data[field]:
                if not VerificationUtil.is_valid_email(data[field]):
                    return jsonify({'error': '邮箱格式不正确'}), 400
            setattr(user, field, data[field])
    
    db.session.commit()
    
    return jsonify({
        'message': '资料更新成功',
        'user': user.to_dict()
    }), 200

@user_bp.route('/avatar', methods=['POST'])
@jwt_required()
def upload_avatar():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    if 'avatar' not in request.files:
        return jsonify({'error': '请选择图片文件'}), 400
    
    file = request.files['avatar']
    file_path = FileUploadUtil.save_file(file, 'images')
    
    if not file_path:
        return jsonify({'error': '文件上传失败'}), 500
    
    if user.avatar:
        FileUploadUtil.delete_file(user.avatar)
    
    user.avatar = file_path
    db.session.commit()
    
    return jsonify({
        'message': '头像上传成功',
        'avatar': file_path
    }), 200

@user_bp.route('/switch-role', methods=['POST'])
@jwt_required()
def switch_role():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    new_role = data.get('role')
    
    if not new_role or new_role.upper() not in ['TENANT', 'LANDLORD']:
        return jsonify({'error': '无效的角色类型'}), 400
    
    try:
        user.role = UserRole[new_role.upper()]
        db.session.commit()
        
        return jsonify({
            'message': f'角色切换成功，当前角色：{new_role}',
            'role': user.role.value
        }), 200
    except Exception as e:
        return jsonify({'error': f'角色切换失败: {str(e)}'}), 500

@user_bp.route('/verification', methods=['POST'])
@jwt_required()
def submit_verification():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    if user.verification_status == VerificationStatus.VERIFIED:
        return jsonify({'error': '您已完成实名认证'}), 400
    
    data = request.form.to_dict() if request.form else {}
    
    real_name = data.get('real_name')
    id_card = data.get('id_card')
    
    if not all([real_name, id_card]):
        return jsonify({'error': '请填写真实姓名和身份证号'}), 400
    
    if not VerificationUtil.is_valid_id_card(id_card):
        return jsonify({'error': '身份证号格式不正确'}), 400
    
    id_card_front = None
    id_card_back = None
    
    if 'id_card_front' in request.files:
        id_card_front = FileUploadUtil.save_file(request.files['id_card_front'], 'images')
    
    if 'id_card_back' in request.files:
        id_card_back = FileUploadUtil.save_file(request.files['id_card_back'], 'images')
    
    user.real_name = real_name
    user.id_card = id_card
    if id_card_front:
        user.id_card_front = id_card_front
    if id_card_back:
        user.id_card_back = id_card_back
    user.verification_status = VerificationStatus.PENDING
    
    db.session.commit()
    
    return jsonify({
        'message': '实名认证申请已提交，请等待审核',
        'status': user.verification_status.value
    }), 200

@user_bp.route('/verification-status', methods=['GET'])
@jwt_required()
def get_verification_status():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    return jsonify({
        'status': user.verification_status.value if user.verification_status else None,
        'real_name': EncryptionUtil.mask_id_card(user.real_name) if user.real_name else None,
        'id_card': EncryptionUtil.mask_id_card(user.id_card) if user.id_card else None,
        'verification_time': user.verification_time.isoformat() if user.verification_time else None
    }), 200

@user_bp.route('/favorites', methods=['GET'])
@jwt_required()
def get_favorites():
    user_id = get_jwt_identity()
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    
    query = Favorite.query.filter_by(user_id=user_id).order_by(Favorite.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    favorites = []
    for fav in pagination.items:
        house = House.query.get(fav.house_id)
        if house:
            house_dict = house.to_dict()
            house_dict['favorited_at'] = fav.created_at.isoformat()
            favorites.append(house_dict)
    
    return jsonify({
        'favorites': favorites,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@user_bp.route('/favorites/<int:house_id>', methods=['POST'])
@jwt_required()
def toggle_favorite(house_id):
    user_id = get_jwt_identity()
    
    house = House.query.get(house_id)
    if not house:
        return jsonify({'error': '房源不存在'}), 404
    
    favorite = Favorite.query.filter_by(user_id=user_id, house_id=house_id).first()
    
    if favorite:
        db.session.delete(favorite)
        house.favorite_count = max(0, house.favorite_count - 1)
        is_favorited = False
        message = '已取消收藏'
    else:
        favorite = Favorite(user_id=user_id, house_id=house_id)
        db.session.add(favorite)
        house.favorite_count += 1
        is_favorited = True
        message = '收藏成功'
    
    db.session.commit()
    
    return jsonify({
        'message': message,
        'is_favorited': is_favorited,
        'favorite_count': house.favorite_count
    }), 200

@user_bp.route('/balance', methods=['GET'])
@jwt_required()
def get_balance():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    return jsonify({
        'balance': user.balance,
        'credit_score': user.credit_score
    }), 200

@user_bp.route('/my-houses', methods=['GET'])
@jwt_required()
def get_my_houses():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    
    query = House.query.filter_by(landlord_id=user_id)
    
    if status:
        try:
            from app.models import HouseStatus
            query = query.filter_by(status=HouseStatus[status.upper()])
        except:
            pass
    
    query = query.order_by(House.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    houses = [h.to_dict() for h in pagination.items]
    
    return jsonify({
        'houses': houses,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

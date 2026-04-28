from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime
from app import db
from app.models import (
    User, House, HouseStatus, VerificationStatus, 
    HouseReview, Complaint, ComplaintStatus
)
from app.utils.file_upload import FileUploadUtil
from app.utils.encryption import EncryptionUtil
import json

security_bp = Blueprint('security', __name__)

@security_bp.route('/house-reviews/pending', methods=['GET'])
@jwt_required()
def get_pending_house_reviews():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or user.role != 'admin':
        return jsonify({'error': '无权访问'}), 403
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    review_type = request.args.get('review_type')
    
    query = HouseReview.query.filter_by(status=VerificationStatus.PENDING)
    
    if review_type:
        query = query.filter_by(review_type=review_type)
    
    query = query.order_by(HouseReview.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    reviews = []
    for review in pagination.items:
        review_dict = review.to_dict()
        
        house = House.query.get(review.house_id)
        if house:
            review_dict['house_title'] = house.title
            review_dict['house_address'] = house.address
        
        reviewer = User.query.get(review.reviewer_id)
        if reviewer:
            review_dict['reviewer_name'] = reviewer.nickname
        
        reviews.append(review_dict)
    
    return jsonify({
        'reviews': reviews,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@security_bp.route('/house-reviews/<int:review_id>/process', methods=['POST'])
@jwt_required()
def process_house_review(review_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or user.role != 'admin':
        return jsonify({'error': '无权操作'}), 403
    
    review = HouseReview.query.get(review_id)
    
    if not review:
        return jsonify({'error': '审核记录不存在'}), 404
    
    if review.status != VerificationStatus.PENDING:
        return jsonify({'error': '该审核已被处理'}), 400
    
    data = request.get_json()
    action = data.get('action')
    comment = data.get('comment', '')
    
    if action == 'approve':
        review.status = VerificationStatus.VERIFIED
        
        if review.review_type in ['publish', 'update']:
            house = House.query.get(review.house_id)
            if house:
                house.review_status = VerificationStatus.VERIFIED
                house.status = HouseStatus.AVAILABLE
    elif action == 'reject':
        review.status = VerificationStatus.REJECTED
        
        if review.review_type in ['publish', 'update']:
            house = House.query.get(review.house_id)
            if house:
                house.review_status = VerificationStatus.REJECTED
                house.review_comment = comment
    else:
        return jsonify({'error': '无效的操作类型'}), 400
    
    review.comment = comment
    review.processed_at = datetime.utcnow()
    review.processed_by = user_id
    
    db.session.commit()
    
    return jsonify({
        'message': f'审核已{("通过" if action == "approve" else "拒绝")}',
        'review': review.to_dict()
    }), 200

@security_bp.route('/complaints', methods=['POST'])
@jwt_required()
def submit_complaint():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.form.to_dict() if request.form else {}
    
    complaint_type = data.get('complaint_type')
    title = data.get('title')
    content = data.get('content')
    target_user_id = data.get('target_user_id', type=int)
    target_house_id = data.get('target_house_id', type=int)
    
    if not all([complaint_type, title, content]):
        return jsonify({'error': '缺少必要参数'}), 400
    
    valid_types = ['house', 'user', 'service', 'payment', 'other']
    if complaint_type not in valid_types:
        return jsonify({'error': '无效的投诉类型'}), 400
    
    complaint = Complaint(
        complainant_id=user_id,
        target_user_id=target_user_id,
        target_house_id=target_house_id,
        complaint_type=complaint_type,
        title=title,
        content=content,
        status=ComplaintStatus.PENDING
    )
    
    if 'images' in request.files:
        images = FileUploadUtil.save_multiple_files(request.files.getlist('images'), 'images')
        if images:
            complaint.images = json.dumps(images, ensure_ascii=False)
    
    db.session.add(complaint)
    db.session.commit()
    
    return jsonify({
        'message': '投诉已提交，请等待处理',
        'complaint': complaint.to_dict()
    }), 201

@security_bp.route('/complaints', methods=['GET'])
@jwt_required()
def get_complaints():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    
    if user.role == 'admin':
        query = Complaint.query
    else:
        query = Complaint.query.filter_by(complainant_id=user_id)
    
    if status:
        try:
            status_enum = ComplaintStatus[status.upper()]
            query = query.filter(Complaint.status == status_enum)
        except:
            pass
    
    query = query.order_by(Complaint.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    complaints = []
    for complaint in pagination.items:
        complaint_dict = complaint.to_dict()
        
        complainant = User.query.get(complaint.complainant_id)
        if complainant:
            complaint_dict['complainant_name'] = complainant.nickname
        
        if complaint.target_user_id:
            target_user = User.query.get(complaint.target_user_id)
            if target_user:
                complaint_dict['target_user_name'] = target_user.nickname
        
        if complaint.target_house_id:
            house = House.query.get(complaint.target_house_id)
            if house:
                complaint_dict['house_title'] = house.title
                complaint_dict['house_address'] = house.address
        
        complaints.append(complaint_dict)
    
    return jsonify({
        'complaints': complaints,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@security_bp.route('/complaints/<int:complaint_id>', methods=['GET'])
@jwt_required()
def get_complaint_detail(complaint_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    complaint = Complaint.query.get(complaint_id)
    
    if not complaint:
        return jsonify({'error': '投诉不存在'}), 404
    
    if user.role != 'admin' and complaint.complainant_id != user_id:
        return jsonify({'error': '无权查看此投诉'}), 403
    
    complaint_dict = complaint.to_dict()
    
    complainant = User.query.get(complaint.complainant_id)
    if complainant:
        complaint_dict['complainant_name'] = complainant.nickname
        complaint_dict['complainant_phone'] = complainant.phone
    
    if complaint.target_user_id:
        target_user = User.query.get(complaint.target_user_id)
        if target_user:
            complaint_dict['target_user_name'] = target_user.nickname
            complaint_dict['target_user_phone'] = target_user.phone
    
    if complaint.target_house_id:
        house = House.query.get(complaint.target_house_id)
        if house:
            complaint_dict['house'] = house.to_dict()
    
    if complaint.processed_by:
        processor = User.query.get(complaint.processed_by)
        if processor:
            complaint_dict['processor_name'] = processor.nickname
    
    return jsonify({'complaint': complaint_dict}), 200

@security_bp.route('/complaints/<int:complaint_id>/process', methods=['POST'])
@jwt_required()
def process_complaint(complaint_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or user.role != 'admin':
        return jsonify({'error': '无权操作'}), 403
    
    complaint = Complaint.query.get(complaint_id)
    
    if not complaint:
        return jsonify({'error': '投诉不存在'}), 404
    
    if complaint.status == ComplaintStatus.RESOLVED or complaint.status == ComplaintStatus.CLOSED:
        return jsonify({'error': '该投诉已处理完毕'}), 400
    
    data = request.get_json()
    action = data.get('action')
    response = data.get('response', '')
    
    if action == 'process':
        complaint.status = ComplaintStatus.PROCESSING
        complaint.admin_response = response
        message = '投诉已标记为处理中'
    elif action == 'resolve':
        complaint.status = ComplaintStatus.RESOLVED
        complaint.admin_response = response
        complaint.processed_at = datetime.utcnow()
        complaint.processed_by = user_id
        message = '投诉已解决'
    elif action == 'close':
        complaint.status = ComplaintStatus.CLOSED
        complaint.admin_response = response
        complaint.processed_at = datetime.utcnow()
        complaint.processed_by = user_id
        message = '投诉已关闭'
    else:
        return jsonify({'error': '无效的操作类型'}), 400
    
    db.session.commit()
    
    return jsonify({
        'message': message,
        'complaint': complaint.to_dict()
    }), 200

@security_bp.route('/user-verifications/pending', methods=['GET'])
@jwt_required()
def get_pending_verifications():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or user.role != 'admin':
        return jsonify({'error': '无权访问'}), 403
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    
    query = User.query.filter_by(verification_status=VerificationStatus.PENDING).filter(
        User.real_name.isnot(None),
        User.id_card.isnot(None)
    )
    
    query = query.order_by(User.created_at.asc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    users = []
    for u in pagination.items:
        user_dict = {
            'id': u.id,
            'phone': u.phone,
            'nickname': u.nickname,
            'avatar': u.avatar,
            'real_name': EncryptionUtil.mask_id_card(u.real_name) if u.real_name else None,
            'id_card': EncryptionUtil.mask_id_card(u.id_card) if u.id_card else None,
            'id_card_front': u.id_card_front,
            'id_card_back': u.id_card_back,
            'created_at': u.created_at.isoformat() if u.created_at else None
        }
        users.append(user_dict)
    
    return jsonify({
        'users': users,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@security_bp.route('/user-verifications/<int:user_id>/process', methods=['POST'])
@jwt_required()
def process_user_verification(user_id):
    admin_id = get_jwt_identity()
    admin = User.query.get(admin_id)
    
    if not admin or admin.role != 'admin':
        return jsonify({'error': '无权操作'}), 403
    
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    if user.verification_status != VerificationStatus.PENDING:
        return jsonify({'error': '该用户实名认证状态不是待审核'}), 400
    
    data = request.get_json()
    action = data.get('action')
    
    if action == 'approve':
        user.verification_status = VerificationStatus.VERIFIED
        user.verification_time = datetime.utcnow()
        message = '实名认证已通过'
    elif action == 'reject':
        user.verification_status = VerificationStatus.REJECTED
        message = '实名认证已拒绝'
    else:
        return jsonify({'error': '无效的操作类型'}), 400
    
    db.session.commit()
    
    return jsonify({
        'message': message,
        'user_id': user_id,
        'status': user.verification_status.value
    }), 200

@security_bp.route('/audit-log', methods=['GET'])
@jwt_required()
def get_audit_log():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or user.role != 'admin':
        return jsonify({'error': '无权访问'}), 403
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    action_type = request.args.get('action_type')
    target_type = request.args.get('target_type')
    
    house_reviews = HouseReview.query.filter(HouseReview.status != VerificationStatus.PENDING)
    complaints = Complaint.query.filter(Complaint.status != ComplaintStatus.PENDING)
    user_verifications = User.query.filter(User.verification_status != VerificationStatus.PENDING)
    
    audit_logs = []
    
    for hr in house_reviews.all():
        log = {
            'id': f'hr_{hr.id}',
            'action_type': f'house_review_{hr.status.value}',
            'target_type': 'house',
            'target_id': hr.house_id,
            'action_time': hr.processed_at.isoformat() if hr.processed_at else None,
            'operator_id': hr.processed_by,
            'detail': hr.comment
        }
        audit_logs.append(log)
    
    for c in complaints.all():
        log = {
            'id': f'c_{c.id}',
            'action_type': f'complaint_{c.status.value}',
            'target_type': 'complaint',
            'target_id': c.id,
            'action_time': c.processed_at.isoformat() if c.processed_at else None,
            'operator_id': c.processed_by,
            'detail': c.admin_response
        }
        audit_logs.append(log)
    
    for uv in user_verifications.all():
        if uv.verification_time:
            log = {
                'id': f'uv_{uv.id}',
                'action_type': f'verification_{uv.verification_status.value}',
                'target_type': 'user',
                'target_id': uv.id,
                'action_time': uv.verification_time.isoformat() if uv.verification_time else None,
                'operator_id': None,
                'detail': None
            }
            audit_logs.append(log)
    
    audit_logs.sort(key=lambda x: x['action_time'] or '', reverse=True)
    
    total = len(audit_logs)
    start = (page - 1) * per_page
    end = start + per_page
    paginated = audit_logs[start:end]
    
    return jsonify({
        'audit_logs': paginated,
        'total': total,
        'pages': (total + per_page - 1) // per_page,
        'current_page': page
    }), 200

@security_bp.route('/suspicious-activity', methods=['GET'])
@jwt_required()
def get_suspicious_activity():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or user.role != 'admin':
        return jsonify({'error': '无权访问'}), 403
    
    suspicious = []
    
    low_credit_users = User.query.filter(User.credit_score < 60).all()
    for u in low_credit_users:
        suspicious.append({
            'type': 'low_credit',
            'user_id': u.id,
            'user_name': u.nickname,
            'credit_score': u.credit_score,
            'message': '用户信用分过低'
        })
    
    unverified_landlords = User.query.filter(
        User.role == 'landlord',
        User.verification_status != VerificationStatus.VERIFIED
    ).all()
    for u in unverified_landlords:
        suspicious.append({
            'type': 'unverified_landlord',
            'user_id': u.id,
            'user_name': u.nickname,
            'message': '房东未完成实名认证'
        })
    
    pending_houses = House.query.filter_by(review_status=VerificationStatus.PENDING).all()
    for h in pending_houses:
        suspicious.append({
            'type': 'pending_review',
            'house_id': h.id,
            'house_title': h.title,
            'message': '房源待审核'
        })
    
    pending_complaints = Complaint.query.filter_by(status=ComplaintStatus.PENDING).all()
    for c in pending_complaints:
        suspicious.append({
            'type': 'pending_complaint',
            'complaint_id': c.id,
            'title': c.title,
            'message': '投诉待处理'
        })
    
    return jsonify({
        'suspicious_activities': suspicious,
        'count': len(suspicious)
    }), 200

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime, date
from decimal import Decimal
from app import db
from app.models import (
    User, House, HouseStatus, Appointment, RentalContract, 
    RentalStatus, Payment, PaymentStatus, VerificationStatus,
    AppointmentStatus
)
from app.utils.contract_generator import ContractGenerator
from app.utils.file_upload import FileUploadUtil
from app.utils.rate_limit import rate_limit
from app.utils.jwt_blacklist import jwt_required_with_blacklist
import json

rental_bp = Blueprint('rental', __name__)

@rental_bp.route('/appointments', methods=['GET'])
@jwt_required_with_blacklist()
def get_appointments():
    user_id = get_jwt_identity()
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    
    query = Appointment.query.filter(
        db.or_(Appointment.tenant_id == user_id, Appointment.landlord_id == user_id)
    )
    
    if status:
        try:
            status_enum = AppointmentStatus[status.upper()]
            query = query.filter(Appointment.status == status_enum)
        except (KeyError, ValueError):
            pass
    
    query = query.order_by(Appointment.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    appointments = []
    for appt in pagination.items:
        appt_dict = appt.to_dict()
        
        house = House.query.get(appt.house_id)
        if house:
            appt_dict['house_title'] = house.title
            appt_dict['house_address'] = house.address
            appt_dict['house_price'] = float(house.price) if house.price else 0
            appt_dict['main_image'] = house.main_image
        
        tenant = User.query.get(appt.tenant_id)
        if tenant:
            appt_dict['tenant_name'] = tenant.nickname
            appt_dict['tenant_avatar'] = tenant.avatar
        
        appointments.append(appt_dict)
    
    return jsonify({
        'appointments': appointments,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@rental_bp.route('/appointments', methods=['POST'])
@jwt_required_with_blacklist()
@rate_limit(limit=5, window_seconds=60, key_prefix='create_appointment')
def create_appointment():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    
    house_id = data.get('house_id')
    appointment_date = data.get('appointment_date')
    appointment_time = data.get('appointment_time')
    contact_name = data.get('contact_name')
    contact_phone = data.get('contact_phone')
    message = data.get('message')
    
    if not all([house_id, appointment_date, appointment_time, contact_name, contact_phone]):
        return jsonify({'error': '缺少必要参数'}), 400
    
    house = House.query.get(house_id)
    if not house:
        return jsonify({'error': '房源不存在'}), 404
    
    if house.status != HouseStatus.AVAILABLE:
        return jsonify({'error': '该房源当前不可预约'}), 400
    
    try:
        appointment_date = datetime.strptime(appointment_date, '%Y-%m-%d').date()
    except:
        return jsonify({'error': '日期格式不正确，应为YYYY-MM-DD'}), 400
    
    if appointment_date < date.today():
        return jsonify({'error': '预约日期不能早于今天'}), 400
    
    existing = Appointment.query.filter(
        Appointment.tenant_id == user_id,
        Appointment.house_id == house_id,
        Appointment.status.in_([AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED])
    ).first()
    
    if existing:
        return jsonify({'error': '您已预约过该房源，请等待房东回复'}), 400
    
    appointment = Appointment(
        tenant_id=user_id,
        house_id=house_id,
        landlord_id=house.landlord_id,
        appointment_date=appointment_date,
        appointment_time=appointment_time,
        contact_name=contact_name,
        contact_phone=contact_phone,
        message=message,
        status=AppointmentStatus.PENDING
    )
    
    db.session.add(appointment)
    db.session.commit()
    
    return jsonify({
        'message': '预约成功，请等待房东确认',
        'appointment': appointment.to_dict()
    }), 201

@rental_bp.route('/appointments/<int:appointment_id>/confirm', methods=['POST'])
@jwt_required_with_blacklist()
def confirm_appointment(appointment_id):
    user_id = get_jwt_identity()
    appointment = Appointment.query.get(appointment_id)
    
    if not appointment:
        return jsonify({'error': '预约不存在'}), 404
    
    if appointment.landlord_id != user_id:
        return jsonify({'error': '无权操作此预约'}), 403
    
    if appointment.status != AppointmentStatus.PENDING:
        return jsonify({'error': '该预约已被处理'}), 400
    
    data = request.get_json()
    action = data.get('action')
    response = data.get('response')
    
    if action == 'confirm':
        appointment.status = AppointmentStatus.CONFIRMED
        appointment.landlord_response = response or '房东已确认预约'
        message = '预约已确认'
    elif action == 'reject':
        appointment.status = AppointmentStatus.REJECTED
        appointment.landlord_response = response or '房东拒绝了预约'
        message = '预约已拒绝'
    else:
        return jsonify({'error': '无效的操作类型'}), 400
    
    db.session.commit()
    
    return jsonify({
        'message': message,
        'appointment': appointment.to_dict()
    }), 200

@rental_bp.route('/appointments/<int:appointment_id>/cancel', methods=['POST'])
@jwt_required_with_blacklist()
def cancel_appointment(appointment_id):
    user_id = get_jwt_identity()
    appointment = Appointment.query.get(appointment_id)
    
    if not appointment:
        return jsonify({'error': '预约不存在'}), 404
    
    if appointment.tenant_id != user_id and appointment.landlord_id != user_id:
        return jsonify({'error': '无权取消此预约'}), 403
    
    if appointment.status not in [AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED]:
        return jsonify({'error': '该预约已无法取消'}), 400
    
    appointment.status = AppointmentStatus.CANCELLED
    db.session.commit()
    
    return jsonify({'message': '预约已取消'}), 200

@rental_bp.route('/contracts', methods=['GET'])
@jwt_required_with_blacklist()
def get_contracts():
    user_id = get_jwt_identity()
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    role = request.args.get('role')
    
    query = RentalContract.query
    
    if role == 'tenant':
        query = query.filter(RentalContract.tenant_id == user_id)
    elif role == 'landlord':
        query = query.filter(RentalContract.landlord_id == user_id)
    else:
        query = query.filter(
            db.or_(RentalContract.tenant_id == user_id, RentalContract.landlord_id == user_id)
        )
    
    if status:
        try:
            status_enum = RentalStatus[status.upper()]
            query = query.filter(RentalContract.status == status_enum)
        except:
            pass
    
    query = query.order_by(RentalContract.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    contracts = []
    for contract in pagination.items:
        contract_dict = contract.to_dict()
        
        house = House.query.get(contract.house_id)
        if house:
            contract_dict['house_title'] = house.title
            contract_dict['house_address'] = house.address
        
        tenant = User.query.get(contract.tenant_id)
        if tenant:
            contract_dict['tenant_name'] = tenant.nickname
            contract_dict['tenant_phone'] = tenant.phone
        
        landlord = User.query.get(contract.landlord_id)
        if landlord:
            contract_dict['landlord_name'] = landlord.nickname
            contract_dict['landlord_phone'] = landlord.phone
        
        contracts.append(contract_dict)
    
    return jsonify({
        'contracts': contracts,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@rental_bp.route('/contracts', methods=['POST'])
@jwt_required_with_blacklist()
@rate_limit(limit=3, window_seconds=60, key_prefix='create_contract')
def create_contract():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    
    house_id = data.get('house_id')
    tenant_id = data.get('tenant_id')
    start_date = data.get('start_date')
    end_date = data.get('end_date')
    rent_amount = data.get('rent_amount')
    deposit_amount = data.get('deposit_amount', 0)
    payment_cycle = data.get('payment_cycle', 'month')
    special_terms = data.get('special_terms')
    
    if not all([house_id, tenant_id, start_date, end_date, rent_amount]):
        return jsonify({'error': '缺少必要参数'}), 400
    
    house = House.query.get(house_id)
    if not house:
        return jsonify({'error': '房源不存在'}), 404
    
    if house.landlord_id != user_id:
        return jsonify({'error': '只有房东才能创建合同'}), 403
    
    tenant = User.query.get(tenant_id)
    if not tenant:
        return jsonify({'error': '租客不存在'}), 404
    
    try:
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    except:
        return jsonify({'error': '日期格式不正确，应为YYYY-MM-DD'}), 400
    
    if end_date <= start_date:
        return jsonify({'error': '结束日期必须晚于开始日期'}), 400
    
    try:
        rent_amount = Decimal(str(rent_amount))
        deposit_amount = Decimal(str(deposit_amount))
        if rent_amount <= Decimal('0') or deposit_amount < Decimal('0'):
            raise ValueError()
    except:
        return jsonify({'error': '金额格式无效'}), 400
    
    contract_no = ContractGenerator.generate_contract_no()
    
    contract = RentalContract(
        contract_no=contract_no,
        tenant_id=tenant_id,
        landlord_id=user_id,
        house_id=house_id,
        start_date=start_date,
        end_date=end_date,
        rent_amount=rent_amount,
        deposit_amount=deposit_amount,
        payment_cycle=payment_cycle,
        special_terms=special_terms,
        status=RentalStatus.PENDING
    )
    
    db.session.add(contract)
    db.session.commit()
    
    contract_context = {
        'contract_no': contract_no,
        'landlord_name': user.real_name or user.nickname,
        'landlord_id_card': user.id_card or '',
        'landlord_phone': user.phone or '',
        'tenant_name': tenant.real_name or tenant.nickname,
        'tenant_id_card': tenant.id_card or '',
        'tenant_phone': tenant.phone or '',
        'house_address': house.address,
        'house_area': house.area or 0,
        'house_rooms': house.rooms or 0,
        'house_bathrooms': house.bathrooms or 0,
        'start_date': start_date.strftime('%Y年%m月%d日'),
        'end_date': end_date.strftime('%Y年%m月%d日'),
        'rent_amount': float(rent_amount),
        'deposit_amount': float(deposit_amount),
        'payment_cycle': '每月' if payment_cycle == 'month' else '每季度',
        'special_terms': special_terms,
        'sign_date': datetime.now().strftime('%Y年%m月%d日')
    }
    
    html_content = ContractGenerator.render_contract_template('rental_contract', contract_context)
    
    return jsonify({
        'message': '合同创建成功',
        'contract': contract.to_dict(),
        'contract_html': html_content
    }), 201

@rental_bp.route('/contracts/<int:contract_id>/sign', methods=['POST'])
@jwt_required_with_blacklist()
def sign_contract(contract_id):
    user_id = get_jwt_identity()
    contract = RentalContract.query.get(contract_id)
    
    if not contract:
        return jsonify({'error': '合同不存在'}), 404
    
    data = request.get_json()
    signature = data.get('signature')
    
    if contract.tenant_id == user_id:
        if contract.tenant_signature:
            return jsonify({'error': '您已签署过此合同'}), 400
        contract.tenant_signature = signature or '已签署'
        contract.tenant_sign_time = datetime.utcnow()
        role = 'tenant'
    elif contract.landlord_id == user_id:
        if contract.landlord_signature:
            return jsonify({'error': '您已签署过此合同'}), 400
        contract.landlord_signature = signature or '已签署'
        contract.landlord_sign_time = datetime.utcnow()
        role = 'landlord'
    else:
        return jsonify({'error': '无权签署此合同'}), 403
    
    if contract.tenant_signature and contract.landlord_signature:
        contract.status = RentalStatus.ACTIVE
        
        house = House.query.get(contract.house_id)
        if house:
            house.status = HouseStatus.RENTED
    
    db.session.commit()
    
    return jsonify({
        'message': f'{role}签署成功',
        'contract': contract.to_dict(),
        'both_signed': contract.tenant_signature and contract.landlord_signature
    }), 200

@rental_bp.route('/contracts/<int:contract_id>', methods=['GET'])
@jwt_required_with_blacklist()
def get_contract_detail(contract_id):
    user_id = get_jwt_identity()
    contract = RentalContract.query.get(contract_id)
    
    if not contract:
        return jsonify({'error': '合同不存在'}), 404
    
    if contract.tenant_id != user_id and contract.landlord_id != user_id:
        return jsonify({'error': '无权查看此合同'}), 403
    
    contract_dict = contract.to_dict()
    
    house = House.query.get(contract.house_id)
    if house:
        contract_dict['house'] = house.to_dict()
    
    tenant = User.query.get(contract.tenant_id)
    if tenant:
        contract_dict['tenant'] = {
            'id': tenant.id,
            'nickname': tenant.nickname,
            'phone': tenant.phone,
            'real_name': tenant.real_name
        }
    
    landlord = User.query.get(contract.landlord_id)
    if landlord:
        contract_dict['landlord'] = {
            'id': landlord.id,
            'nickname': landlord.nickname,
            'phone': landlord.phone,
            'real_name': landlord.real_name
        }
    
    return jsonify({'contract': contract_dict}), 200

@rental_bp.route('/contracts/<int:contract_id>/terminate', methods=['POST'])
@jwt_required_with_blacklist()
def terminate_contract(contract_id):
    user_id = get_jwt_identity()
    contract = RentalContract.query.get(contract_id)
    
    if not contract:
        return jsonify({'error': '合同不存在'}), 404
    
    if contract.tenant_id != user_id and contract.landlord_id != user_id:
        return jsonify({'error': '无权操作此合同'}), 403
    
    if contract.status != RentalStatus.ACTIVE:
        return jsonify({'error': '只有进行中的合同才能终止'}), 400
    
    data = request.get_json()
    reason = data.get('reason', '')
    
    contract.status = RentalStatus.TERMINATED
    
    house = House.query.get(contract.house_id)
    if house:
        house.status = HouseStatus.AVAILABLE
    
    db.session.commit()
    
    return jsonify({
        'message': '合同已终止',
        'contract': contract.to_dict()
    }), 200

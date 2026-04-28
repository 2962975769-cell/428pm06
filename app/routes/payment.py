from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime
from app import db
from app.models import User, RentalContract, Payment, PaymentStatus, RentalStatus
import uuid
import json

payment_bp = Blueprint('payment', __name__)

def generate_payment_no():
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    random_suffix = uuid.uuid4().hex[:6].upper()
    return f"PAY{timestamp}{random_suffix}"

@payment_bp.route('/create', methods=['POST'])
@jwt_required()
def create_payment():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    
    contract_id = data.get('contract_id')
    payment_type = data.get('payment_type')
    amount = data.get('amount')
    payment_method = data.get('payment_method', 'wechat')
    
    if not all([contract_id, payment_type, amount]):
        return jsonify({'error': '缺少必要参数'}), 400
    
    contract = RentalContract.query.get(contract_id)
    if not contract:
        return jsonify({'error': '合同不存在'}), 404
    
    if contract.tenant_id != user_id:
        return jsonify({'error': '只能支付自己的合同'}), 403
    
    if contract.status != RentalStatus.ACTIVE:
        return jsonify({'error': '只有生效的合同才能支付'}), 400
    
    amount = float(amount)
    if amount <= 0:
        return jsonify({'error': '支付金额必须大于0'}), 400
    
    payment_no = generate_payment_no()
    
    payment = Payment(
        payment_no=payment_no,
        user_id=user_id,
        contract_id=contract_id,
        amount=amount,
        payment_type=payment_type,
        payment_method=payment_method,
        status=PaymentStatus.PENDING
    )
    
    db.session.add(payment)
    db.session.commit()
    
    payment_info = {
        'payment_no': payment_no,
        'amount': amount,
        'payment_type': payment_type,
        'payment_method': payment_method,
        'contract_id': contract_id
    }
    
    pay_params = _generate_pay_params(payment_info)
    
    return jsonify({
        'message': '支付订单创建成功',
        'payment': payment.to_dict(),
        'pay_params': pay_params
    }), 201

def _generate_pay_params(payment_info):
    return {
        'appid': 'your-appid',
        'timeStamp': str(int(datetime.now().timestamp())),
        'nonceStr': uuid.uuid4().hex,
        'package': f"prepay_id={uuid.uuid4().hex}",
        'signType': 'RSA',
        'paySign': 'mock_signature'
    }

@payment_bp.route('/callback', methods=['POST'])
def payment_callback():
    data = request.get_json() or request.form.to_dict()
    
    payment_no = data.get('out_trade_no')
    transaction_id = data.get('transaction_id')
    result_code = data.get('result_code')
    
    if not payment_no:
        return jsonify({'return_code': 'FAIL', 'return_msg': '缺少订单号'}), 400
    
    payment = Payment.query.filter_by(payment_no=payment_no).first()
    
    if not payment:
        return jsonify({'return_code': 'FAIL', 'return_msg': '订单不存在'}), 404
    
    if payment.status == PaymentStatus.SUCCESS:
        return jsonify({'return_code': 'SUCCESS'}), 200
    
    if result_code == 'SUCCESS':
        payment.status = PaymentStatus.SUCCESS
        payment.transaction_id = transaction_id
        payment.paid_at = datetime.utcnow()
        
        if payment.contract_id:
            contract = RentalContract.query.get(payment.contract_id)
            if contract:
                landlord = User.query.get(contract.landlord_id)
                if landlord:
                    landlord.balance += payment.amount
        
        tenant = User.query.get(payment.user_id)
        if tenant:
            if tenant.balance >= payment.amount:
                tenant.balance -= payment.amount
        
        db.session.commit()
        
        return jsonify({'return_code': 'SUCCESS'}), 200
    else:
        payment.status = PaymentStatus.FAILED
        db.session.commit()
        
        return jsonify({'return_code': 'FAIL', 'return_msg': '支付失败'}), 400

@payment_bp.route('/<int:payment_id>', methods=['GET'])
@jwt_required()
def get_payment_detail(payment_id):
    user_id = get_jwt_identity()
    payment = Payment.query.get(payment_id)
    
    if not payment:
        return jsonify({'error': '支付记录不存在'}), 404
    
    if payment.user_id != user_id:
        contract = RentalContract.query.get(payment.contract_id)
        if not contract or contract.landlord_id != user_id:
            return jsonify({'error': '无权查看此支付记录'}), 403
    
    payment_dict = payment.to_dict()
    
    contract = RentalContract.query.get(payment.contract_id)
    if contract:
        house = House.query.get(contract.house_id) if contract.house_id else None
        payment_dict['contract_info'] = {
            'house_title': house.title if house else None,
            'house_address': house.address if house else None,
            'start_date': contract.start_date.isoformat() if contract.start_date else None,
            'end_date': contract.end_date.isoformat() if contract.end_date else None
        }
    
    return jsonify({'payment': payment_dict}), 200

@payment_bp.route('/my-payments', methods=['GET'])
@jwt_required()
def get_my_payments():
    user_id = get_jwt_identity()
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    payment_type = request.args.get('payment_type')
    
    query = Payment.query.filter_by(user_id=user_id)
    
    if status:
        try:
            status_enum = PaymentStatus[status.upper()]
            query = query.filter(Payment.status == status_enum)
        except:
            pass
    
    if payment_type:
        query = query.filter(Payment.payment_type == payment_type)
    
    query = query.order_by(Payment.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    payments = []
    for p in pagination.items:
        payment_dict = p.to_dict()
        
        contract = RentalContract.query.get(p.contract_id)
        if contract:
            house = House.query.get(contract.house_id) if contract.house_id else None
            payment_dict['house_title'] = house.title if house else None
            payment_dict['house_address'] = house.address if house else None
        
        payments.append(payment_dict)
    
    return jsonify({
        'payments': payments,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@payment_bp.route('/recharge', methods=['POST'])
@jwt_required()
def recharge():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    amount = data.get('amount')
    payment_method = data.get('payment_method', 'wechat')
    
    if not amount or float(amount) <= 0:
        return jsonify({'error': '充值金额必须大于0'}), 400
    
    amount = float(amount)
    payment_no = generate_payment_no()
    
    payment = Payment(
        payment_no=payment_no,
        user_id=user_id,
        amount=amount,
        payment_type='recharge',
        payment_method=payment_method,
        status=PaymentStatus.PENDING
    )
    
    db.session.add(payment)
    db.session.commit()
    
    pay_params = _generate_pay_params({
        'payment_no': payment_no,
        'amount': amount,
        'payment_type': 'recharge'
    })
    
    return jsonify({
        'message': '充值订单创建成功',
        'payment': payment.to_dict(),
        'pay_params': pay_params
    }), 201

@payment_bp.route('/withdraw', methods=['POST'])
@jwt_required()
def withdraw():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    amount = data.get('amount')
    bank_account = data.get('bank_account')
    bank_name = data.get('bank_name')
    
    if not all([amount, bank_account, bank_name]):
        return jsonify({'error': '缺少必要参数'}), 400
    
    amount = float(amount)
    if amount <= 0:
        return jsonify({'error': '提现金额必须大于0'}), 400
    
    if user.balance < amount:
        return jsonify({'error': '余额不足'}), 400
    
    user.balance -= amount
    
    payment_no = generate_payment_no()
    payment = Payment(
        payment_no=payment_no,
        user_id=user_id,
        amount=-amount,
        payment_type='withdraw',
        status=PaymentStatus.PENDING
    )
    
    db.session.add(payment)
    db.session.commit()
    
    return jsonify({
        'message': '提现申请已提交',
        'payment': payment.to_dict(),
        'remaining_balance': user.balance
    }), 200

@payment_bp.route('/balance/history', methods=['GET'])
@jwt_required()
def get_balance_history():
    user_id = get_jwt_identity()
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    
    query = Payment.query.filter_by(user_id=user_id).filter(
        Payment.payment_type.in_(['recharge', 'withdraw', 'rent', 'deposit'])
    ).order_by(Payment.created_at.desc())
    
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    history = []
    for p in pagination.items:
        history.append({
            'id': p.id,
            'payment_no': p.payment_no,
            'amount': p.amount,
            'payment_type': p.payment_type,
            'status': p.status.value if p.status else None,
            'created_at': p.created_at.isoformat() if p.created_at else None
        })
    
    user = User.query.get(user_id)
    
    return jsonify({
        'current_balance': user.balance if user else 0,
        'history': history,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

from app.models import House

from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from app import db
from app.models import (
    User, RentalContract, Payment, PaymentStatus, RentalStatus,
    House, Transaction, TransactionType
)
from app.utils.financial import (
    to_decimal, check_balance_sufficient, 
    freeze_balance, unfreeze_balance, 
    deduct_balance, add_balance, transfer_balance,
    PaymentSignature, generate_transaction_no
)
from app.utils.rate_limit import rate_limit
from app.utils.jwt_blacklist import jwt_required_with_blacklist
import uuid
import json
import hashlib

payment_bp = Blueprint('payment', __name__)

MIN_WITHDRAW_AMOUNT = Decimal('10.00')
MAX_WITHDRAW_AMOUNT = Decimal('50000.00')
WITHDRAW_FEE_RATE = Decimal('0.001')

def generate_payment_no():
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    random_suffix = uuid.uuid4().hex[:6].upper()
    return f"PAY{timestamp}{random_suffix}"

def get_wechat_api_key():
    return current_app.config.get('WECHAT_API_KEY', '')

@payment_bp.route('/create', methods=['POST'])
@jwt_required_with_blacklist()
@rate_limit(limit=10, window_seconds=60, key_prefix='payment_create')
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
    
    try:
        amount = to_decimal(amount)
        if amount <= Decimal('0'):
            raise ValueError()
    except:
        return jsonify({'error': '支付金额无效'}), 400
    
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
    
    pay_params = _generate_pay_params(payment, user)
    
    return jsonify({
        'message': '支付订单创建成功',
        'payment': payment.to_dict(),
        'pay_params': pay_params
    }), 201

def _generate_pay_params(payment: Payment, user: User):
    from flask import current_app
    
    appid = current_app.config.get('WECHAT_APPID', '')
    mch_id = current_app.config.get('WECHAT_MCH_ID', '')
    api_key = get_wechat_api_key()
    
    if not appid or not mch_id or not api_key:
        return {
            'appid': 'mock_appid',
            'timeStamp': str(int(datetime.now().timestamp())),
            'nonceStr': uuid.uuid4().hex,
            'package': f"prepay_id={uuid.uuid4().hex}",
            'signType': 'RSA',
            'paySign': 'mock_signature',
            'note': '微信支付参数未配置，这是模拟数据'
        }
    
    params = {
        'appid': appid,
        'mch_id': mch_id,
        'nonce_str': uuid.uuid4().hex,
        'body': f'租房支付-{payment.payment_type}',
        'out_trade_no': payment.payment_no,
        'total_fee': int(payment.amount * 100),
        'spbill_create_ip': request.remote_addr or '127.0.0.1',
        'notify_url': current_app.config.get('PAYMENT_CALLBACK_URL', ''),
        'trade_type': 'JSAPI',
        'openid': user.openid if user.openid else ''
    }
    
    sign = PaymentSignature.generate_wechat_sign(params, api_key)
    params['sign'] = sign
    
    return {
        'appid': params['appid'],
        'timeStamp': str(int(datetime.now().timestamp())),
        'nonceStr': params['nonce_str'],
        'package': f"prepay_id={uuid.uuid4().hex}",
        'signType': 'MD5',
        'paySign': sign
    }

@payment_bp.route('/callback', methods=['POST'])
def payment_callback():
    data = request.get_json() or request.form.to_dict()
    
    if not data:
        try:
            xml_data = request.data.decode('utf-8')
            import xml.etree.ElementTree as ET
            root = ET.fromstring(xml_data)
            data = {child.tag: child.text for child in root}
        except:
            pass
    
    api_key = get_wechat_api_key()
    if api_key and 'sign' in data:
        received_sign = data.pop('sign', None)
        if not PaymentSignature.verify_wechat_sign(data, api_key):
            current_app.logger.warning(f"Payment callback signature verification failed: {data}")
            return _build_xml_response('FAIL', '签名验证失败'), 400
    
    payment_no = data.get('out_trade_no') or data.get('transaction_id')
    transaction_id = data.get('transaction_id')
    result_code = data.get('result_code', data.get('return_code', 'SUCCESS'))
    
    if not payment_no:
        return _build_xml_response('FAIL', '缺少订单号'), 400
    
    payment = Payment.query.filter(
        db.or_(
            Payment.payment_no == payment_no,
            Payment.transaction_id == payment_no
        )
    ).first()
    
    if not payment:
        return _build_xml_response('FAIL', '订单不存在'), 404
    
    if payment.status == PaymentStatus.SUCCESS:
        return _build_xml_response('SUCCESS', 'OK'), 200
    
    try:
        if result_code == 'SUCCESS' or result_code == 'success':
            payment.status = PaymentStatus.SUCCESS
            payment.transaction_id = transaction_id
            payment.paid_at = datetime.utcnow()
            payment.callback_data = json.dumps(data, ensure_ascii=False)
            
            tenant = User.query.get(payment.user_id)
            if not tenant:
                return _build_xml_response('FAIL', '用户不存在'), 404
            
            if payment.payment_type == 'recharge':
                add_balance(
                    tenant.id, 
                    payment.amount, 
                    TransactionType.RECHARGE,
                    description=f'充值 - 订单号: {payment.payment_no}',
                    reference_id=payment.id,
                    reference_type='payment'
                )
            else:
                if payment.contract_id:
                    contract = RentalContract.query.get(payment.contract_id)
                    if contract:
                        landlord = User.query.get(contract.landlord_id)
                        if landlord:
                            transfer_balance(
                                tenant.id,
                                landlord.id,
                                payment.amount,
                                description=f'租金支付 - 合同: {contract.contract_no}',
                                reference_id=contract.id
                            )
            
            db.session.commit()
            
            return _build_xml_response('SUCCESS', 'OK'), 200
        else:
            payment.status = PaymentStatus.FAILED
            payment.callback_data = json.dumps(data, ensure_ascii=False)
            db.session.commit()
            
            return _build_xml_response('FAIL', '支付失败'), 400
            
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Payment callback error: {str(e)}")
        return _build_xml_response('FAIL', '处理失败'), 500

def _build_xml_response(return_code: str, return_msg: str) -> str:
    xml = f'''<xml>
    <return_code><![CDATA[{return_code}]]></return_code>
    <return_msg><![CDATA[{return_msg}]]></return_msg>
</xml>'''
    return xml, 200

@payment_bp.route('/<int:payment_id>', methods=['GET'])
@jwt_required_with_blacklist()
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
@jwt_required_with_blacklist()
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
@jwt_required_with_blacklist()
@rate_limit(limit=5, window_seconds=60, key_prefix='recharge')
def recharge():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    amount = data.get('amount')
    payment_method = data.get('payment_method', 'wechat')
    
    try:
        amount = to_decimal(amount)
        if amount <= Decimal('0'):
            raise ValueError()
    except:
        return jsonify({'error': '充值金额无效'}), 400
    
    min_recharge = Decimal('1.00')
    max_recharge = Decimal('10000.00')
    
    if amount < min_recharge:
        return jsonify({'error': f'最低充值金额为 {min_recharge} 元'}), 400
    
    if amount > max_recharge:
        return jsonify({'error': f'单次充值金额不能超过 {max_recharge} 元'}), 400
    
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
    
    pay_params = _generate_pay_params(payment, user)
    
    return jsonify({
        'message': '充值订单创建成功',
        'payment': payment.to_dict(),
        'pay_params': pay_params
    }), 201

@payment_bp.route('/withdraw', methods=['POST'])
@jwt_required_with_blacklist()
@rate_limit(limit=3, window_seconds=3600, key_prefix='withdraw')
def withdraw():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    amount = data.get('amount')
    bank_account = data.get('bank_account')
    bank_name = data.get('bank_name')
    account_name = data.get('account_name')
    
    if not all([amount, bank_account, bank_name, account_name]):
        return jsonify({'error': '缺少必要参数'}), 400
    
    try:
        amount = to_decimal(amount)
        if amount <= Decimal('0'):
            raise ValueError()
    except:
        return jsonify({'error': '提现金额无效'}), 400
    
    if amount < MIN_WITHDRAW_AMOUNT:
        return jsonify({'error': f'最低提现金额为 {MIN_WITHDRAW_AMOUNT} 元'}), 400
    
    if amount > MAX_WITHDRAW_AMOUNT:
        return jsonify({'error': f'单次提现金额不能超过 {MAX_WITHDRAW_AMOUNT} 元'}), 400
    
    if user.balance < amount:
        return jsonify({'error': '余额不足'}), 400
    
    pending_withdraws = Payment.query.filter_by(
        user_id=user_id,
        payment_type='withdraw',
        status=PaymentStatus.PENDING
    ).count()
    
    if pending_withdraws > 0:
        return jsonify({'error': '您有未完成的提现申请，请等待处理'}), 400
    
    freeze_balance(
        user_id, 
        amount, 
        description=f'提现冻结 - 金额: {amount} 元'
    )
    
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
        'message': '提现申请已提交，预计1-3个工作日到账',
        'payment': payment.to_dict(),
        'frozen_balance': float(user.frozen_balance) if user.frozen_balance else 0.0,
        'available_balance': float(user.balance) if user.balance else 0.0
    }), 200

@payment_bp.route('/withdraw/cancel', methods=['POST'])
@jwt_required_with_blacklist()
def cancel_withdraw():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    payment_id = data.get('payment_id')
    
    if not payment_id:
        return jsonify({'error': '请提供提现订单ID'}), 400
    
    payment = Payment.query.get(payment_id)
    
    if not payment:
        return jsonify({'error': '提现订单不存在'}), 404
    
    if payment.user_id != user_id:
        return jsonify({'error': '无权操作此订单'}), 403
    
    if payment.status != PaymentStatus.PENDING:
        return jsonify({'error': '只有待处理的提现申请可以取消'}), 400
    
    amount = abs(payment.amount)
    
    unfreeze_balance(
        user_id,
        amount,
        description=f'取消提现 - 订单号: {payment.payment_no}'
    )
    
    payment.status = PaymentStatus.CANCELLED
    db.session.commit()
    
    return jsonify({
        'message': '提现申请已取消',
        'available_balance': float(user.balance) if user.balance else 0.0
    }), 200

@payment_bp.route('/balance', methods=['GET'])
@jwt_required_with_blacklist()
def get_balance():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    return jsonify({
        'balance': float(user.balance) if user.balance else 0.0,
        'frozen_balance': float(user.frozen_balance) if user.frozen_balance else 0.0,
        'available_balance': float(user.balance) if user.balance else 0.0,
        'credit_score': user.credit_score
    }), 200

@payment_bp.route('/balance/history', methods=['GET'])
@jwt_required_with_blacklist()
def get_balance_history():
    user_id = get_jwt_identity()
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    transaction_type = request.args.get('type')
    
    query = Transaction.query.filter_by(user_id=user_id)
    
    if transaction_type:
        try:
            type_enum = TransactionType[transaction_type.upper()]
            query = query.filter(Transaction.transaction_type == type_enum)
        except:
            pass
    
    query = query.order_by(Transaction.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    history = [t.to_dict() for t in pagination.items]
    
    user = User.query.get(user_id)
    
    return jsonify({
        'current_balance': float(user.balance) if user else 0.0,
        'frozen_balance': float(user.frozen_balance) if user else 0.0,
        'history': history,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@payment_bp.route('/balance/statistics', methods=['GET'])
@jwt_required_with_blacklist()
def get_balance_statistics():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    from sqlalchemy import func
    from datetime import datetime, timedelta
    
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    
    today_income = db.session.query(func.sum(Transaction.amount)).filter(
        Transaction.user_id == user_id,
        Transaction.amount > 0,
        Transaction.created_at >= today_start
    ).scalar() or Decimal('0')
    
    today_expense = db.session.query(func.sum(Transaction.amount)).filter(
        Transaction.user_id == user_id,
        Transaction.amount < 0,
        Transaction.created_at >= today_start
    ).scalar() or Decimal('0')
    
    month_income = db.session.query(func.sum(Transaction.amount)).filter(
        Transaction.user_id == user_id,
        Transaction.amount > 0,
        Transaction.created_at >= month_start
    ).scalar() or Decimal('0')
    
    month_expense = db.session.query(func.sum(Transaction.amount)).filter(
        Transaction.user_id == user_id,
        Transaction.amount < 0,
        Transaction.created_at >= month_start
    ).scalar() or Decimal('0')
    
    return jsonify({
        'current_balance': float(user.balance) if user.balance else 0.0,
        'frozen_balance': float(user.frozen_balance) if user.frozen_balance else 0.0,
        'today': {
            'income': float(today_income),
            'expense': float(abs(today_expense)),
            'net': float(today_income - abs(today_expense))
        },
        'this_month': {
            'income': float(month_income),
            'expense': float(abs(month_expense)),
            'net': float(month_income - abs(month_expense))
        }
    }), 200

from app.models import House

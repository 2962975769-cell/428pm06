import hashlib
import uuid
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
from flask import current_app
from app import db
from app.models import User, Transaction, TransactionType, Payment

def generate_transaction_no() -> str:
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    random_suffix = uuid.uuid4().hex[:6].upper()
    return f"TX{timestamp}{random_suffix}"

def to_decimal(value) -> Decimal:
    if value is None:
        return Decimal('0.00')
    if isinstance(value, Decimal):
        return value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return Decimal(str(value)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

def check_balance_sufficient(user_id: int, amount: Decimal) -> bool:
    user = User.query.get(user_id)
    if not user:
        return False
    return user.balance >= amount

def freeze_balance(user_id: int, amount: Decimal, description: str = '') -> Optional[Transaction]:
    user = User.query.get(user_id)
    if not user:
        return None
    
    amount = to_decimal(amount)
    
    if user.balance < amount:
        return None
    
    balance_before = user.balance
    user.balance -= amount
    user.frozen_balance = (user.frozen_balance or Decimal('0.00')) + amount
    
    transaction = Transaction(
        transaction_no=generate_transaction_no(),
        user_id=user_id,
        transaction_type=TransactionType.DEPOSIT,
        amount=amount,
        balance_before=balance_before,
        balance_after=user.balance,
        description=description or '冻结余额'
    )
    
    db.session.add(transaction)
    
    return transaction

def unfreeze_balance(user_id: int, amount: Decimal, description: str = '') -> Optional[Transaction]:
    user = User.query.get(user_id)
    if not user:
        return None
    
    amount = to_decimal(amount)
    
    frozen = user.frozen_balance or Decimal('0.00')
    if frozen < amount:
        return None
    
    balance_before = user.balance
    user.balance += amount
    user.frozen_balance = frozen - amount
    
    transaction = Transaction(
        transaction_no=generate_transaction_no(),
        user_id=user_id,
        transaction_type=TransactionType.REFUND,
        amount=amount,
        balance_before=balance_before,
        balance_after=user.balance,
        description=description or '解冻余额'
    )
    
    db.session.add(transaction)
    
    return transaction

def deduct_balance(user_id: int, amount: Decimal, transaction_type: TransactionType, 
                    description: str = '', reference_id: int = None, 
                    reference_type: str = None) -> Optional[Transaction]:
    user = User.query.get(user_id)
    if not user:
        return None
    
    amount = to_decimal(amount)
    
    if user.balance < amount:
        return None
    
    balance_before = user.balance
    user.balance -= amount
    
    transaction = Transaction(
        transaction_no=generate_transaction_no(),
        user_id=user_id,
        transaction_type=transaction_type,
        amount=-amount,
        balance_before=balance_before,
        balance_after=user.balance,
        reference_id=reference_id,
        reference_type=reference_type,
        description=description
    )
    
    db.session.add(transaction)
    
    return transaction

def add_balance(user_id: int, amount: Decimal, transaction_type: TransactionType,
                description: str = '', reference_id: int = None,
                reference_type: str = None) -> Optional[Transaction]:
    user = User.query.get(user_id)
    if not user:
        return None
    
    amount = to_decimal(amount)
    balance_before = user.balance
    user.balance += amount
    
    transaction = Transaction(
        transaction_no=generate_transaction_no(),
        user_id=user_id,
        transaction_type=transaction_type,
        amount=amount,
        balance_before=balance_before,
        balance_after=user.balance,
        reference_id=reference_id,
        reference_type=reference_type,
        description=description
    )
    
    db.session.add(transaction)
    
    return transaction

def transfer_balance(from_user_id: int, to_user_id: int, amount: Decimal,
                     description: str = '', reference_id: int = None) -> bool:
    amount = to_decimal(amount)
    
    from_user = User.query.get(from_user_id)
    to_user = User.query.get(to_user_id)
    
    if not from_user or not to_user:
        return False
    
    if from_user.balance < amount:
        return False
    
    from_balance_before = from_user.balance
    from_user.balance -= amount
    
    to_balance_before = to_user.balance
    to_user.balance += amount
    
    from_transaction = Transaction(
        transaction_no=generate_transaction_no(),
        user_id=from_user_id,
        transaction_type=TransactionType.RENT,
        amount=-amount,
        balance_before=from_balance_before,
        balance_after=from_user.balance,
        reference_id=reference_id,
        reference_type='transfer',
        description=description or f'转账给用户{to_user_id}'
    )
    
    to_transaction = Transaction(
        transaction_no=generate_transaction_no(),
        user_id=to_user_id,
        transaction_type=TransactionType.RENT,
        amount=amount,
        balance_before=to_balance_before,
        balance_after=to_user.balance,
        reference_id=reference_id,
        reference_type='transfer',
        description=description or f'收到用户{from_user_id}转账'
    )
    
    db.session.add(from_transaction)
    db.session.add(to_transaction)
    
    return True

class PaymentSignature:
    @staticmethod
    def generate_sign(params: dict, api_key: str) -> str:
        sorted_params = sorted(params.items(), key=lambda x: x[0])
        
        sign_str = '&'.join([f'{k}={v}' for k, v in sorted_params if v is not None and v != ''])
        sign_str += f'&key={api_key}'
        
        sign = hashlib.md5(sign_str.encode('utf-8')).hexdigest().upper()
        
        return sign
    
    @staticmethod
    def verify_sign(params: dict, api_key: str, sign_key: str = 'sign') -> bool:
        if sign_key not in params:
            return False
        
        received_sign = params[sign_key]
        params_without_sign = {k: v for k, v in params.items() if k != sign_key}
        
        calculated_sign = PaymentSignature.generate_sign(params_without_sign, api_key)
        
        return calculated_sign.upper() == received_sign.upper()
    
    @staticmethod
    def generate_wechat_sign(params: dict, api_key: str) -> str:
        return PaymentSignature.generate_sign(params, api_key)
    
    @staticmethod
    def verify_wechat_sign(params: dict, api_key: str) -> bool:
        return PaymentSignature.verify_sign(params, api_key, 'sign')

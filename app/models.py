from datetime import datetime
from decimal import Decimal
from app import db
from werkzeug.security import generate_password_hash, check_password_hash
import enum

class UserRole(enum.Enum):
    TENANT = 'tenant'
    LANDLORD = 'landlord'
    ADMIN = 'admin'

class VerificationStatus(enum.Enum):
    PENDING = 'pending'
    VERIFIED = 'verified'
    REJECTED = 'rejected'

class HouseStatus(enum.Enum):
    AVAILABLE = 'available'
    RENTED = 'rented'
    RESERVED = 'reserved'
    UNDER_REVIEW = 'under_review'

class RentalStatus(enum.Enum):
    PENDING = 'pending'
    ACTIVE = 'active'
    COMPLETED = 'completed'
    CANCELLED = 'cancelled'
    TERMINATED = 'terminated'

class PaymentStatus(enum.Enum):
    PENDING = 'pending'
    SUCCESS = 'success'
    FAILED = 'failed'
    REFUNDED = 'refunded'

class ReviewStatus(enum.Enum):
    PENDING = 'pending'
    APPROVED = 'approved'
    REJECTED = 'rejected'

class ComplaintStatus(enum.Enum):
    PENDING = 'pending'
    PROCESSING = 'processing'
    RESOLVED = 'resolved'
    CLOSED = 'closed'

class AppointmentStatus(enum.Enum):
    PENDING = 'pending'
    CONFIRMED = 'confirmed'
    REJECTED = 'rejected'
    CANCELLED = 'cancelled'
    COMPLETED = 'completed'

class TransactionType(enum.Enum):
    RECHARGE = 'recharge'
    WITHDRAW = 'withdraw'
    RENT = 'rent'
    DEPOSIT = 'deposit'
    REFUND = 'refund'

class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    openid = db.Column(db.String(100), unique=True, nullable=True)
    phone = db.Column(db.String(20), unique=True, nullable=True)
    email = db.Column(db.String(100), unique=True, nullable=True)
    password_hash = db.Column(db.String(256), nullable=False)
    nickname = db.Column(db.String(50), nullable=True)
    avatar = db.Column(db.String(500), nullable=True)
    role = db.Column(db.Enum(UserRole), default=UserRole.TENANT)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)
    last_login = db.Column(db.DateTime, nullable=True)
    
    real_name = db.Column(db.String(50), nullable=True)
    id_card = db.Column(db.String(18), nullable=True)
    id_card_front = db.Column(db.String(500), nullable=True)
    id_card_back = db.Column(db.String(500), nullable=True)
    verification_status = db.Column(db.Enum(VerificationStatus), default=VerificationStatus.PENDING)
    verification_time = db.Column(db.DateTime, nullable=True)
    
    balance = db.Column(db.Numeric(12, 2), default=Decimal('0.00'))
    frozen_balance = db.Column(db.Numeric(12, 2), default=Decimal('0.00'))
    credit_score = db.Column(db.Integer, default=100)
    
    login_attempts = db.Column(db.Integer, default=0)
    last_failed_login = db.Column(db.DateTime, nullable=True)
    locked_until = db.Column(db.DateTime, nullable=True)
    
    favorites = db.relationship('Favorite', backref='user', lazy='dynamic')
    appointments = db.relationship('Appointment', backref='tenant', lazy='dynamic')
    rental_contracts = db.relationship('RentalContract', foreign_keys='RentalContract.tenant_id', backref='tenant', lazy='dynamic')
    landlord_contracts = db.relationship('RentalContract', foreign_keys='RentalContract.landlord_id', backref='landlord', lazy='dynamic')
    reviews = db.relationship('Review', backref='user', lazy='dynamic')
    posts = db.relationship('CommunityPost', backref='author', lazy='dynamic')
    sent_messages = db.relationship('Message', foreign_keys='Message.sender_id', backref='sender', lazy='dynamic')
    received_messages = db.relationship('Message', foreign_keys='Message.receiver_id', backref='receiver', lazy='dynamic')
    complaints = db.relationship('Complaint', backref='complainant', lazy='dynamic')
    payments = db.relationship('Payment', backref='user', lazy='dynamic')
    transactions = db.relationship('Transaction', backref='user', lazy='dynamic')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_locked(self):
        if self.locked_until and self.locked_until > datetime.utcnow():
            return True
        return False
    
    def to_dict(self):
        return {
            'id': self.id,
            'phone': self.phone,
            'email': self.email,
            'nickname': self.nickname,
            'avatar': self.avatar,
            'role': self.role.value if self.role else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'is_verified': self.verification_status == VerificationStatus.VERIFIED,
            'verification_status': self.verification_status.value if self.verification_status else None,
            'credit_score': self.credit_score,
            'balance': float(self.balance) if self.balance else 0.0,
            'is_locked': self.is_locked()
        }

class House(db.Model):
    __tablename__ = 'houses'
    
    id = db.Column(db.Integer, primary_key=True)
    landlord_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    price = db.Column(db.Numeric(12, 2), nullable=False)
    price_unit = db.Column(db.String(20), default='month')
    area = db.Column(db.Float, nullable=True)
    rooms = db.Column(db.Integer, nullable=True)
    bathrooms = db.Column(db.Integer, nullable=True)
    floor = db.Column(db.Integer, nullable=True)
    total_floors = db.Column(db.Integer, nullable=True)
    orientation = db.Column(db.String(20), nullable=True)
    decoration = db.Column(db.String(50), nullable=True)
    house_type = db.Column(db.String(50), nullable=True)
    
    province = db.Column(db.String(50), nullable=True)
    city = db.Column(db.String(50), nullable=True)
    district = db.Column(db.String(50), nullable=True)
    address = db.Column(db.String(200), nullable=False)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    
    facilities = db.Column(db.Text, nullable=True)
    tags = db.Column(db.Text, nullable=True)
    
    main_image = db.Column(db.String(500), nullable=True)
    images = db.Column(db.Text, nullable=True)
    vr_url = db.Column(db.String(500), nullable=True)
    
    status = db.Column(db.Enum(HouseStatus), default=HouseStatus.UNDER_REVIEW)
    review_status = db.Column(db.Enum(VerificationStatus), default=VerificationStatus.PENDING)
    review_comment = db.Column(db.Text, nullable=True)
    
    view_count = db.Column(db.Integer, default=0)
    favorite_count = db.Column(db.Integer, default=0)
    rating = db.Column(db.Float, default=0.0)
    review_count = db.Column(db.Integer, default=0)
    
    publish_time = db.Column(db.DateTime, default=datetime.utcnow)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    landlord = db.relationship('User', backref='houses', lazy=True)
    favorites = db.relationship('Favorite', backref='house', lazy='dynamic')
    appointments = db.relationship('Appointment', backref='house', lazy='dynamic')
    contracts = db.relationship('RentalContract', backref='house', lazy='dynamic')
    reviews = db.relationship('Review', backref='house', lazy='dynamic')
    price_history = db.relationship('PriceHistory', backref='house', lazy='dynamic')
    
    def to_dict(self):
        return {
            'id': self.id,
            'landlord_id': self.landlord_id,
            'title': self.title,
            'description': self.description,
            'price': float(self.price) if self.price else 0.0,
            'price_unit': self.price_unit,
            'area': self.area,
            'rooms': self.rooms,
            'bathrooms': self.bathrooms,
            'floor': self.floor,
            'total_floors': self.total_floors,
            'orientation': self.orientation,
            'decoration': self.decoration,
            'house_type': self.house_type,
            'province': self.province,
            'city': self.city,
            'district': self.district,
            'address': self.address,
            'latitude': self.latitude,
            'longitude': self.longitude,
            'facilities': self.facilities,
            'tags': self.tags,
            'main_image': self.main_image,
            'images': self.images,
            'vr_url': self.vr_url,
            'status': self.status.value if self.status else None,
            'review_status': self.review_status.value if self.review_status else None,
            'view_count': self.view_count,
            'favorite_count': self.favorite_count,
            'rating': self.rating,
            'review_count': self.review_count,
            'publish_time': self.publish_time.isoformat() if self.publish_time else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Favorite(db.Model):
    __tablename__ = 'favorites'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    house_id = db.Column(db.Integer, db.ForeignKey('houses.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    __table_args__ = (db.UniqueConstraint('user_id', 'house_id'),)

class Appointment(db.Model):
    __tablename__ = 'appointments'
    
    id = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    house_id = db.Column(db.Integer, db.ForeignKey('houses.id'), nullable=False)
    landlord_id = db.Column(db.Integer, nullable=False)
    
    appointment_date = db.Column(db.Date, nullable=False)
    appointment_time = db.Column(db.String(20), nullable=False)
    contact_name = db.Column(db.String(50), nullable=False)
    contact_phone = db.Column(db.String(20), nullable=False)
    message = db.Column(db.Text, nullable=True)
    
    status = db.Column(db.Enum(AppointmentStatus), default=AppointmentStatus.PENDING)
    landlord_response = db.Column(db.Text, nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'tenant_id': self.tenant_id,
            'house_id': self.house_id,
            'landlord_id': self.landlord_id,
            'appointment_date': self.appointment_date.isoformat() if self.appointment_date else None,
            'appointment_time': self.appointment_time,
            'contact_name': self.contact_name,
            'contact_phone': self.contact_phone,
            'message': self.message,
            'status': self.status.value if self.status else None,
            'landlord_response': self.landlord_response,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class RentalContract(db.Model):
    __tablename__ = 'rental_contracts'
    
    id = db.Column(db.Integer, primary_key=True)
    contract_no = db.Column(db.String(50), unique=True, nullable=False)
    tenant_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    landlord_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    house_id = db.Column(db.Integer, db.ForeignKey('houses.id'), nullable=False)
    
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    rent_amount = db.Column(db.Numeric(12, 2), nullable=False)
    deposit_amount = db.Column(db.Numeric(12, 2), nullable=False)
    payment_cycle = db.Column(db.String(20), default='month')
    
    tenant_signature = db.Column(db.String(500), nullable=True)
    landlord_signature = db.Column(db.String(500), nullable=True)
    tenant_sign_time = db.Column(db.DateTime, nullable=True)
    landlord_sign_time = db.Column(db.DateTime, nullable=True)
    
    contract_pdf = db.Column(db.String(500), nullable=True)
    status = db.Column(db.Enum(RentalStatus), default=RentalStatus.PENDING)
    
    special_terms = db.Column(db.Text, nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    payments = db.relationship('Payment', backref='contract', lazy='dynamic')
    
    def to_dict(self):
        return {
            'id': self.id,
            'contract_no': self.contract_no,
            'tenant_id': self.tenant_id,
            'landlord_id': self.landlord_id,
            'house_id': self.house_id,
            'start_date': self.start_date.isoformat() if self.start_date else None,
            'end_date': self.end_date.isoformat() if self.end_date else None,
            'rent_amount': float(self.rent_amount) if self.rent_amount else 0.0,
            'deposit_amount': float(self.deposit_amount) if self.deposit_amount else 0.0,
            'payment_cycle': self.payment_cycle,
            'tenant_signed': self.tenant_signature is not None,
            'landlord_signed': self.landlord_signature is not None,
            'status': self.status.value if self.status else None,
            'special_terms': self.special_terms,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Transaction(db.Model):
    __tablename__ = 'transactions'
    
    id = db.Column(db.Integer, primary_key=True)
    transaction_no = db.Column(db.String(50), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    transaction_type = db.Column(db.Enum(TransactionType), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    balance_before = db.Column(db.Numeric(12, 2), nullable=False)
    balance_after = db.Column(db.Numeric(12, 2), nullable=False)
    
    reference_id = db.Column(db.Integer, nullable=True)
    reference_type = db.Column(db.String(50), nullable=True)
    
    description = db.Column(db.String(200), nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'transaction_no': self.transaction_no,
            'user_id': self.user_id,
            'transaction_type': self.transaction_type.value if self.transaction_type else None,
            'amount': float(self.amount) if self.amount else 0.0,
            'balance_before': float(self.balance_before) if self.balance_before else 0.0,
            'balance_after': float(self.balance_after) if self.balance_after else 0.0,
            'reference_id': self.reference_id,
            'reference_type': self.reference_type,
            'description': self.description,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Payment(db.Model):
    __tablename__ = 'payments'
    
    id = db.Column(db.Integer, primary_key=True)
    payment_no = db.Column(db.String(50), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    contract_id = db.Column(db.Integer, db.ForeignKey('rental_contracts.id'), nullable=True)
    
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    payment_type = db.Column(db.String(50), nullable=False)
    payment_method = db.Column(db.String(50), default='wechat')
    
    status = db.Column(db.Enum(PaymentStatus), default=PaymentStatus.PENDING)
    transaction_id = db.Column(db.String(100), nullable=True)
    
    paid_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    callback_data = db.Column(db.Text, nullable=True)
    
    def to_dict(self):
        return {
            'id': self.id,
            'payment_no': self.payment_no,
            'user_id': self.user_id,
            'contract_id': self.contract_id,
            'amount': float(self.amount) if self.amount else 0.0,
            'payment_type': self.payment_type,
            'payment_method': self.payment_method,
            'status': self.status.value if self.status else None,
            'transaction_id': self.transaction_id,
            'paid_at': self.paid_at.isoformat() if self.paid_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Review(db.Model):
    __tablename__ = 'reviews'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    house_id = db.Column(db.Integer, db.ForeignKey('houses.id'), nullable=False)
    contract_id = db.Column(db.Integer, db.ForeignKey('rental_contracts.id'), nullable=True)
    
    rating = db.Column(db.Integer, nullable=False)
    content = db.Column(db.Text, nullable=True)
    images = db.Column(db.Text, nullable=True)
    
    status = db.Column(db.Enum(ReviewStatus), default=ReviewStatus.PENDING)
    admin_comment = db.Column(db.Text, nullable=True)
    
    is_anonymous = db.Column(db.Boolean, default=False)
    like_count = db.Column(db.Integer, default=0)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'house_id': self.house_id,
            'rating': self.rating,
            'content': self.content,
            'images': self.images,
            'is_anonymous': self.is_anonymous,
            'like_count': self.like_count,
            'status': self.status.value if self.status else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class CommunityPost(db.Model):
    __tablename__ = 'community_posts'
    
    id = db.Column(db.Integer, primary_key=True)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    images = db.Column(db.Text, nullable=True)
    post_type = db.Column(db.String(50), default='general')
    
    view_count = db.Column(db.Integer, default=0)
    like_count = db.Column(db.Integer, default=0)
    comment_count = db.Column(db.Integer, default=0)
    
    is_anonymous = db.Column(db.Boolean, default=False)
    status = db.Column(db.Enum(ReviewStatus), default=ReviewStatus.APPROVED)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    comments = db.relationship('PostComment', backref='post', lazy='dynamic')
    
    def to_dict(self):
        return {
            'id': self.id,
            'author_id': self.author_id,
            'title': self.title,
            'content': self.content,
            'images': self.images,
            'post_type': self.post_type,
            'view_count': self.view_count,
            'like_count': self.like_count,
            'comment_count': self.comment_count,
            'is_anonymous': self.is_anonymous,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class PostComment(db.Model):
    __tablename__ = 'post_comments'
    
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('community_posts.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('post_comments.id'), nullable=True)
    
    content = db.Column(db.Text, nullable=False)
    like_count = db.Column(db.Integer, default=0)
    is_anonymous = db.Column(db.Boolean, default=False)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    children = db.relationship('PostComment', backref=db.backref('parent', remote_side=[id]), lazy='dynamic')
    
    def to_dict(self):
        return {
            'id': self.id,
            'post_id': self.post_id,
            'user_id': self.user_id,
            'parent_id': self.parent_id,
            'content': self.content,
            'like_count': self.like_count,
            'is_anonymous': self.is_anonymous,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Message(db.Model):
    __tablename__ = 'messages'
    
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    content = db.Column(db.Text, nullable=False)
    message_type = db.Column(db.String(20), default='text')
    media_url = db.Column(db.String(500), nullable=True)
    
    is_read = db.Column(db.Boolean, default=False)
    read_at = db.Column(db.DateTime, nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'sender_id': self.sender_id,
            'receiver_id': self.receiver_id,
            'content': self.content,
            'message_type': self.message_type,
            'media_url': self.media_url,
            'is_read': self.is_read,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Complaint(db.Model):
    __tablename__ = 'complaints'
    
    id = db.Column(db.Integer, primary_key=True)
    complainant_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    target_user_id = db.Column(db.Integer, nullable=True)
    target_house_id = db.Column(db.Integer, nullable=True)
    
    complaint_type = db.Column(db.String(50), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    images = db.Column(db.Text, nullable=True)
    
    status = db.Column(db.Enum(ComplaintStatus), default=ComplaintStatus.PENDING)
    admin_response = db.Column(db.Text, nullable=True)
    processed_by = db.Column(db.Integer, nullable=True)
    processed_at = db.Column(db.DateTime, nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'complainant_id': self.complainant_id,
            'target_user_id': self.target_user_id,
            'target_house_id': self.target_house_id,
            'complaint_type': self.complaint_type,
            'title': self.title,
            'content': self.content,
            'images': self.images,
            'status': self.status.value if self.status else None,
            'admin_response': self.admin_response,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class PriceHistory(db.Model):
    __tablename__ = 'price_history'
    
    id = db.Column(db.Integer, primary_key=True)
    house_id = db.Column(db.Integer, db.ForeignKey('houses.id'), nullable=False)
    old_price = db.Column(db.Numeric(12, 2), nullable=False)
    new_price = db.Column(db.Numeric(12, 2), nullable=False)
    change_reason = db.Column(db.String(200), nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'house_id': self.house_id,
            'old_price': float(self.old_price) if self.old_price else 0.0,
            'new_price': float(self.new_price) if self.new_price else 0.0,
            'change_reason': self.change_reason,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class HouseReview(db.Model):
    __tablename__ = 'house_reviews'
    
    id = db.Column(db.Integer, primary_key=True)
    house_id = db.Column(db.Integer, db.ForeignKey('houses.id'), nullable=False)
    reviewer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    review_type = db.Column(db.String(50), nullable=False)
    comment = db.Column(db.Text, nullable=True)
    status = db.Column(db.Enum(VerificationStatus), default=VerificationStatus.PENDING)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    processed_at = db.Column(db.DateTime, nullable=True)
    processed_by = db.Column(db.Integer, nullable=True)
    
    def to_dict(self):
        return {
            'id': self.id,
            'house_id': self.house_id,
            'reviewer_id': self.reviewer_id,
            'review_type': self.review_type,
            'comment': self.comment,
            'status': self.status.value if self.status else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Recommendation(db.Model):
    __tablename__ = 'recommendations'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    house_id = db.Column(db.Integer, db.ForeignKey('houses.id'), nullable=False)
    
    score = db.Column(db.Float, nullable=False)
    reason = db.Column(db.Text, nullable=True)
    recommendation_type = db.Column(db.String(50), default='collaborative')
    
    is_viewed = db.Column(db.Boolean, default=False)
    is_clicked = db.Column(db.Boolean, default=False)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'house_id': self.house_id,
            'score': self.score,
            'reason': self.reason,
            'recommendation_type': self.recommendation_type,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class BlacklistedToken(db.Model):
    __tablename__ = 'blacklisted_tokens'
    
    id = db.Column(db.Integer, primary_key=True)
    jti = db.Column(db.String(36), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    token_type = db.Column(db.String(20), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'jti': self.jti,
            'user_id': self.user_id,
            'token_type': self.token_type,
            'expires_at': self.expires_at.isoformat() if self.expires_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

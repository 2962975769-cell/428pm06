from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime
from sqlalchemy import func
from app import db
from app.models import (
    User, House, CommunityPost, PostComment, Review, 
    ReviewStatus, Message, VerificationStatus
)
from app.utils.file_upload import FileUploadUtil
from app.utils.rate_limit import rate_limit
from app.utils.jwt_blacklist import jwt_required_with_blacklist
import json

community_bp = Blueprint('community', __name__)

@community_bp.route('/posts', methods=['GET'])
def get_posts():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    post_type = request.args.get('post_type')
    
    query = CommunityPost.query.filter_by(status=ReviewStatus.APPROVED)
    
    if post_type:
        query = query.filter(CommunityPost.post_type == post_type)
    
    query = query.order_by(CommunityPost.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    posts = []
    for post in pagination.items:
        post_dict = post.to_dict()
        
        author = User.query.get(post.author_id)
        if author:
            post_dict['author_name'] = '匿名用户' if post.is_anonymous else author.nickname
            post_dict['author_avatar'] = None if post.is_anonymous else author.avatar
        
        posts.append(post_dict)
    
    return jsonify({
        'posts': posts,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@community_bp.route('/posts', methods=['POST'])
@jwt_required_with_blacklist()
@rate_limit(limit=10, window_seconds=300, key_prefix='create_post')
def create_post():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.form.to_dict() if request.form else {}
    
    title = data.get('title')
    content = data.get('content')
    post_type = data.get('post_type', 'general')
    is_anonymous = data.get('is_anonymous', 'false').lower() == 'true'
    
    if not all([title, content]):
        return jsonify({'error': '标题和内容不能为空'}), 400
    
    if len(title) > 200:
        return jsonify({'error': '标题不能超过200字符'}), 400
    if len(content) > 10000:
        return jsonify({'error': '内容不能超过10000字符'}), 400
    
    post = CommunityPost(
        author_id=user_id,
        title=title,
        content=content,
        post_type=post_type,
        is_anonymous=is_anonymous,
        status=ReviewStatus.APPROVED
    )
    
    if 'images' in request.files:
        images = FileUploadUtil.save_multiple_files(request.files.getlist('images'), 'images')
        if images:
            post.images = json.dumps(images, ensure_ascii=False)
    
    db.session.add(post)
    db.session.commit()
    
    return jsonify({
        'message': '发布成功',
        'post': post.to_dict()
    }), 201

@community_bp.route('/posts/<int:post_id>', methods=['GET'])
@rate_limit(limit=100, window_seconds=60, key_prefix='post_detail')
def get_post_detail(post_id):
    post = CommunityPost.query.get(post_id)
    
    if not post or post.status != ReviewStatus.APPROVED:
        return jsonify({'error': '帖子不存在或已被删除'}), 404
    
    db.session.query(CommunityPost).filter(CommunityPost.id == post_id).update(
        {CommunityPost.view_count: CommunityPost.view_count + 1},
        synchronize_session=False
    )
    db.session.commit()
    
    post = CommunityPost.query.get(post_id)
    post_dict = post.to_dict()
    
    author = User.query.get(post.author_id)
    if author:
        post_dict['author_name'] = '匿名用户' if post.is_anonymous else author.nickname
        post_dict['author_avatar'] = None if post.is_anonymous else author.avatar
    
    return jsonify({'post': post_dict}), 200

@community_bp.route('/posts/<int:post_id>/comments', methods=['GET'])
def get_post_comments(post_id):
    post = CommunityPost.query.get(post_id)
    
    if not post:
        return jsonify({'error': '帖子不存在'}), 404
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    
    query = PostComment.query.filter_by(post_id=post_id, parent_id=None).order_by(PostComment.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    comments = []
    for comment in pagination.items:
        comment_dict = comment.to_dict()
        
        user = User.query.get(comment.user_id)
        if user:
            comment_dict['user_name'] = '匿名用户' if comment.is_anonymous else user.nickname
            comment_dict['user_avatar'] = None if comment.is_anonymous else user.avatar
        
        children = []
        for child in comment.children.order_by(PostComment.created_at).all():
            child_dict = child.to_dict()
            child_user = User.query.get(child.user_id)
            if child_user:
                child_dict['user_name'] = '匿名用户' if child.is_anonymous else child_user.nickname
            children.append(child_dict)
        comment_dict['children'] = children
        
        comments.append(comment_dict)
    
    return jsonify({
        'comments': comments,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@community_bp.route('/posts/<int:post_id>/comments', methods=['POST'])
@jwt_required_with_blacklist()
@rate_limit(limit=20, window_seconds=60, key_prefix='add_comment')
def add_comment(post_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    post = CommunityPost.query.get(post_id)
    if not post:
        return jsonify({'error': '帖子不存在'}), 404
    
    data = request.get_json()
    content = data.get('content')
    parent_id = data.get('parent_id')
    is_anonymous = data.get('is_anonymous', False)
    
    if not content or not content.strip():
        return jsonify({'error': '评论内容不能为空'}), 400
    
    if len(content) > 1000:
        return jsonify({'error': '评论不能超过1000字符'}), 400
    
    if parent_id:
        parent_comment = PostComment.query.get(parent_id)
        if not parent_comment or parent_comment.post_id != post_id:
            return jsonify({'error': '父评论不存在'}), 404
    
    comment = PostComment(
        post_id=post_id,
        user_id=user_id,
        parent_id=parent_id,
        content=content,
        is_anonymous=is_anonymous
    )
    
    db.session.add(comment)
    db.session.query(CommunityPost).filter(CommunityPost.id == post_id).update(
        {CommunityPost.comment_count: CommunityPost.comment_count + 1},
        synchronize_session=False
    )
    db.session.commit()
    
    return jsonify({
        'message': '评论成功',
        'comment': comment.to_dict()
    }), 201

@community_bp.route('/posts/<int:post_id>/like', methods=['POST'])
@jwt_required_with_blacklist()
@rate_limit(limit=30, window_seconds=60, key_prefix='like_post')
def like_post(post_id):
    user_id = get_jwt_identity()
    post = CommunityPost.query.get(post_id)
    
    if not post:
        return jsonify({'error': '帖子不存在'}), 404
    
    db.session.query(CommunityPost).filter(CommunityPost.id == post_id).update(
        {CommunityPost.like_count: CommunityPost.like_count + 1},
        synchronize_session=False
    )
    db.session.commit()
    
    post = CommunityPost.query.get(post_id)
    
    return jsonify({
        'message': '点赞成功',
        'like_count': post.like_count
    }), 200

@community_bp.route('/reviews', methods=['GET'])
def get_reviews():
    house_id = request.args.get('house_id', type=int)
    user_id = request.args.get('user_id', type=int)
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    
    query = Review.query.filter_by(status=ReviewStatus.APPROVED)
    
    if house_id:
        query = query.filter_by(house_id=house_id)
    
    if user_id:
        query = query.filter_by(user_id=user_id)
    
    query = query.order_by(Review.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    reviews = []
    for review in pagination.items:
        review_dict = review.to_dict()
        
        user = User.query.get(review.user_id)
        if user:
            review_dict['user_name'] = '匿名用户' if review.is_anonymous else user.nickname
            review_dict['user_avatar'] = None if review.is_anonymous else user.avatar
        
        house = House.query.get(review.house_id)
        if house:
            review_dict['house_title'] = house.title
            review_dict['house_address'] = house.address
        
        reviews.append(review_dict)
    
    return jsonify({
        'reviews': reviews,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@community_bp.route('/reviews', methods=['POST'])
@jwt_required_with_blacklist()
@rate_limit(limit=3, window_seconds=86400, key_prefix='create_review')
def create_review():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.form.to_dict() if request.form else {}
    
    house_id = data.get('house_id')
    rating = data.get('rating')
    content = data.get('content')
    is_anonymous = data.get('is_anonymous', 'false').lower() == 'true'
    
    if not all([house_id, rating]):
        return jsonify({'error': '缺少必要参数'}), 400
    
    house = House.query.get(house_id)
    if not house:
        return jsonify({'error': '房源不存在'}), 404
    
    try:
        rating = int(rating)
        if rating < 1 or rating > 5:
            raise ValueError()
    except:
        return jsonify({'error': '评分必须是1-5的整数'}), 400
    
    existing = Review.query.filter_by(user_id=user_id, house_id=house_id).first()
    if existing:
        return jsonify({'error': '您已经评价过此房源'}), 400
    
    if content and len(content) > 2000:
        return jsonify({'error': '评价内容不能超过2000字符'}), 400
    
    review = Review(
        user_id=user_id,
        house_id=house_id,
        rating=rating,
        content=content,
        is_anonymous=is_anonymous,
        status=ReviewStatus.APPROVED
    )
    
    if 'images' in request.files:
        images = FileUploadUtil.save_multiple_files(request.files.getlist('images'), 'images')
        if images:
            review.images = json.dumps(images, ensure_ascii=False)
    
    db.session.add(review)
    
    db.session.query(House).filter(House.id == house_id).update(
        {House.review_count: House.review_count + 1},
        synchronize_session=False
    )
    
    approved_reviews = Review.query.filter_by(
        house_id=house_id, 
        status=ReviewStatus.APPROVED
    ).all()
    
    total_rating = sum(r.rating for r in approved_reviews) + rating
    new_rating = total_rating / (len(approved_reviews) + 1)
    
    db.session.query(House).filter(House.id == house_id).update(
        {House.rating: new_rating},
        synchronize_session=False
    )
    
    db.session.commit()
    
    return jsonify({
        'message': '评价成功',
        'review': review.to_dict()
    }), 201

@community_bp.route('/reviews/<int:review_id>/like', methods=['POST'])
@jwt_required_with_blacklist()
@rate_limit(limit=30, window_seconds=60, key_prefix='like_review')
def like_review(review_id):
    review = Review.query.get(review_id)
    
    if not review:
        return jsonify({'error': '评价不存在'}), 404
    
    db.session.query(Review).filter(Review.id == review_id).update(
        {Review.like_count: Review.like_count + 1},
        synchronize_session=False
    )
    db.session.commit()
    
    review = Review.query.get(review_id)
    
    return jsonify({
        'message': '点赞成功',
        'like_count': review.like_count
    }), 200

@community_bp.route('/messages', methods=['GET'])
@jwt_required_with_blacklist()
def get_messages():
    user_id = get_jwt_identity()
    other_user_id = request.args.get('other_user_id', type=int)
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    
    if other_user_id:
        query = Message.query.filter(
            db.or_(
                db.and_(Message.sender_id == user_id, Message.receiver_id == other_user_id),
                db.and_(Message.sender_id == other_user_id, Message.receiver_id == user_id)
            )
        )
    else:
        query = Message.query.filter(
            db.or_(Message.sender_id == user_id, Message.receiver_id == user_id)
        )
    
    query = query.order_by(Message.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    messages = []
    for msg in pagination.items:
        msg_dict = msg.to_dict()
        
        sender = User.query.get(msg.sender_id)
        if sender:
            msg_dict['sender_name'] = sender.nickname
            msg_dict['sender_avatar'] = sender.avatar
        
        receiver = User.query.get(msg.receiver_id)
        if receiver:
            msg_dict['receiver_name'] = receiver.nickname
        
        messages.append(msg_dict)
    
    return jsonify({
        'messages': messages,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@community_bp.route('/messages', methods=['POST'])
@jwt_required_with_blacklist()
@rate_limit(limit=60, window_seconds=60, key_prefix='send_message')
def send_message():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    receiver_id = data.get('receiver_id')
    content = data.get('content')
    message_type = data.get('message_type', 'text')
    media_url = data.get('media_url')
    
    if not all([receiver_id, content]):
        return jsonify({'error': '缺少必要参数'}), 400
    
    if receiver_id == user_id:
        return jsonify({'error': '不能给自己发送消息'}), 400
    
    if not content.strip():
        return jsonify({'error': '消息内容不能为空'}), 400
    
    if len(content) > 5000:
        return jsonify({'error': '消息内容不能超过5000字符'}), 400
    
    receiver = User.query.get(receiver_id)
    if not receiver:
        return jsonify({'error': '接收用户不存在'}), 404
    
    message = Message(
        sender_id=user_id,
        receiver_id=receiver_id,
        content=content,
        message_type=message_type,
        media_url=media_url
    )
    
    db.session.add(message)
    db.session.commit()
    
    return jsonify({
        'message': '发送成功',
        'msg': message.to_dict()
    }), 201

@community_bp.route('/messages/unread', methods=['GET'])
@jwt_required_with_blacklist()
def get_unread_count():
    user_id = get_jwt_identity()
    
    unread_count = Message.query.filter_by(
        receiver_id=user_id,
        is_read=False
    ).count()
    
    return jsonify({
        'unread_count': unread_count
    }), 200

@community_bp.route('/messages/<int:message_id>/read', methods=['POST'])
@jwt_required_with_blacklist()
def mark_as_read(message_id):
    user_id = get_jwt_identity()
    message = Message.query.get(message_id)
    
    if not message:
        return jsonify({'error': '消息不存在'}), 404
    
    if message.receiver_id != user_id:
        return jsonify({'error': '无权操作此消息'}), 403
    
    message.is_read = True
    message.read_at = datetime.utcnow()
    db.session.commit()
    
    return jsonify({'message': '已标记为已读'}), 200

@community_bp.route('/conversations', methods=['GET'])
@jwt_required_with_blacklist()
def get_conversations():
    user_id = get_jwt_identity()
    
    messages = Message.query.filter(
        db.or_(Message.sender_id == user_id, Message.receiver_id == user_id)
    ).order_by(Message.created_at.desc()).all()
    
    conversations = {}
    for msg in messages:
        other_id = msg.receiver_id if msg.sender_id == user_id else msg.sender_id
        
        if other_id not in conversations:
            other_user = User.query.get(other_id)
            conversations[other_id] = {
                'other_user_id': other_id,
                'other_user_name': other_user.nickname if other_user else None,
                'other_user_avatar': other_user.avatar if other_user else None,
                'last_message': msg.content,
                'last_message_time': msg.created_at.isoformat() if msg.created_at else None,
                'unread_count': 0
            }
            
            if msg.receiver_id == user_id and not msg.is_read:
                conversations[other_id]['unread_count'] += 1
    
    conversation_list = sorted(
        conversations.values(),
        key=lambda x: x['last_message_time'],
        reverse=True
    )
    
    return jsonify({
        'conversations': conversation_list
    }), 200

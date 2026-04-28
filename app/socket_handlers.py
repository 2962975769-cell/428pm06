from flask import request
from flask_jwt_extended import decode_token
from flask_socketio import emit, join_room, leave_room
from app import socketio, db
from app.models import User, Message
from datetime import datetime

online_users = {}

@socketio.on('connect')
def handle_connect():
    token = request.args.get('token')
    if not token:
        return False
    
    try:
        decoded = decode_token(token)
        user_id = decoded['sub']
        online_users[request.sid] = user_id
        
        user = User.query.get(user_id)
        if user:
            emit('user_online', {'user_id': user_id, 'nickname': user.nickname}, broadcast=True)
        
        return True
    except Exception as e:
        print(f"Socket connect error: {e}")
        return False

@socketio.on('disconnect')
def handle_disconnect():
    user_id = online_users.pop(request.sid, None)
    
    if user_id:
        user = User.query.get(user_id)
        if user:
            emit('user_offline', {'user_id': user_id, 'nickname': user.nickname}, broadcast=True)

@socketio.on('join_room')
def handle_join_room(data):
    room_id = data.get('room_id')
    if room_id:
        join_room(room_id)
        emit('room_joined', {'room_id': room_id})

@socketio.on('leave_room')
def handle_leave_room(data):
    room_id = data.get('room_id')
    if room_id:
        leave_room(room_id)
        emit('room_left', {'room_id': room_id})

@socketio.on('send_message')
def handle_send_message(data):
    user_id = online_users.get(request.sid)
    if not user_id:
        return
    
    receiver_id = data.get('receiver_id')
    content = data.get('content')
    message_type = data.get('message_type', 'text')
    media_url = data.get('media_url')
    
    if not all([receiver_id, content]):
        emit('message_error', {'error': '缺少必要参数'})
        return
    
    receiver = User.query.get(receiver_id)
    if not receiver:
        emit('message_error', {'error': '接收用户不存在'})
        return
    
    message = Message(
        sender_id=user_id,
        receiver_id=receiver_id,
        content=content,
        message_type=message_type,
        media_url=media_url
    )
    
    db.session.add(message)
    db.session.commit()
    
    message_dict = message.to_dict()
    
    sender = User.query.get(user_id)
    if sender:
        message_dict['sender_name'] = sender.nickname
        message_dict['sender_avatar'] = sender.avatar
    
    room_id = f"chat_{min(user_id, receiver_id)}_{max(user_id, receiver_id)}"
    
    emit('new_message', message_dict, room=room_id)
    
    receiver_sids = [sid for sid, uid in online_users.items() if uid == receiver_id]
    for sid in receiver_sids:
        emit('new_message', message_dict, room=sid)

@socketio.on('typing')
def handle_typing(data):
    user_id = online_users.get(request.sid)
    if not user_id:
        return
    
    receiver_id = data.get('receiver_id')
    is_typing = data.get('is_typing', False)
    
    if receiver_id:
        sender = User.query.get(user_id)
        room_id = f"chat_{min(user_id, receiver_id)}_{max(user_id, receiver_id)}"
        
        emit('user_typing', {
            'user_id': user_id,
            'nickname': sender.nickname if sender else None,
            'is_typing': is_typing
        }, room=room_id)

@socketio.on('read_message')
def handle_read_message(data):
    user_id = online_users.get(request.sid)
    if not user_id:
        return
    
    message_id = data.get('message_id')
    if message_id:
        message = Message.query.get(message_id)
        if message and message.receiver_id == user_id:
            message.is_read = True
            message.read_at = datetime.utcnow()
            db.session.commit()
            
            sender_id = message.sender_id
            room_id = f"chat_{min(user_id, sender_id)}_{max(user_id, sender_id)}"
            
            emit('message_read', {
                'message_id': message_id,
                'read_at': message.read_at.isoformat() if message.read_at else None
            }, room=room_id)

@socketio.on('get_online_users')
def handle_get_online_users():
    unique_users = set(online_users.values())
    users_info = []
    
    for user_id in unique_users:
        user = User.query.get(user_id)
        if user:
            users_info.append({
                'user_id': user_id,
                'nickname': user.nickname,
                'avatar': user.avatar
            })
    
    emit('online_users', {'users': users_info, 'count': len(unique_users)})

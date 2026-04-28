from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime, timedelta
from app import db, redis_client
from app.models import (
    User, House, HouseStatus, VerificationStatus, 
    RentalContract, Payment, PriceHistory, Recommendation, Favorite
)
import pandas as pd
import numpy as np
import json
import random

intelligent_bp = Blueprint('intelligent', __name__)

@intelligent_bp.route('/recommendations', methods=['GET'])
@jwt_required()
def get_recommendations():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    recommendation_type = request.args.get('type', 'collaborative')
    
    existing_recommendations = Recommendation.query.filter_by(
        user_id=user_id,
        recommendation_type=recommendation_type
    ).order_by(Recommendation.score.desc()).all()
    
    if existing_recommendations:
        recommended_house_ids = [r.house_id for r in existing_recommendations]
    else:
        recommended_house_ids = _generate_recommendations(user_id, recommendation_type)
    
    query = House.query.filter(
        House.id.in_(recommended_house_ids),
        House.status == HouseStatus.AVAILABLE,
        House.review_status == VerificationStatus.VERIFIED
    )
    
    houses = query.all()
    houses_dict = {h.id: h for h in houses}
    
    sorted_houses = []
    for hid in recommended_house_ids:
        if hid in houses_dict:
            sorted_houses.append(houses_dict[hid])
    
    total = len(sorted_houses)
    start = (page - 1) * per_page
    end = start + per_page
    paginated_houses = sorted_houses[start:end]
    
    result = []
    for h in paginated_houses:
        house_dict = h.to_dict()
        rec = Recommendation.query.filter_by(user_id=user_id, house_id=h.id).first()
        if rec:
            house_dict['recommendation_score'] = rec.score
            house_dict['recommendation_reason'] = rec.reason
        result.append(house_dict)
    
    return jsonify({
        'recommendations': result,
        'total': total,
        'pages': (total + per_page - 1) // per_page,
        'current_page': page
    }), 200

def _generate_recommendations(user_id, recommendation_type):
    user = User.query.get(user_id)
    if not user:
        return []
    
    favorites = Favorite.query.filter_by(user_id=user_id).all()
    favorite_house_ids = [f.house_id for f in favorites]
    
    viewed_houses = _get_viewed_houses(user_id)
    
    all_available_houses = House.query.filter(
        House.status == HouseStatus.AVAILABLE,
        House.review_status == VerificationStatus.VERIFIED
    ).all()
    
    if not all_available_houses:
        return []
    
    house_scores = {}
    
    for house in all_available_houses:
        score = 0.0
        reasons = []
        
        if favorite_house_ids:
            for fav_id in favorite_house_ids:
                fav_house = House.query.get(fav_id)
                if fav_house:
                    similarity = _calculate_house_similarity(house, fav_house)
                    if similarity > 0.5:
                        score += similarity * 20
                        reasons.append('与您收藏的房源相似')
        
        if viewed_houses:
            for view_id in viewed_houses:
                view_house = House.query.get(view_id)
                if view_house:
                    similarity = _calculate_house_similarity(house, view_house)
                    if similarity > 0.5:
                        score += similarity * 15
                        reasons.append('与您浏览过的房源相似')
        
        if house.rating >= 4.0:
            score += 10
            reasons.append('高评分房源')
        
        if house.view_count >= 100:
            score += 5
            reasons.append('热门房源')
        
        if house.review_count >= 5:
            score += 5
            reasons.append('多人评价')
        
        score += random.uniform(0, 5)
        
        house_scores[house.id] = {
            'score': score,
            'reason': '、'.join(reasons) if reasons else '为您精选的优质房源'
        }
    
    sorted_houses = sorted(house_scores.items(), key=lambda x: x[1]['score'], reverse=True)
    
    for house_id, data in sorted_houses[:20]:
        existing = Recommendation.query.filter_by(user_id=user_id, house_id=house_id).first()
        if not existing:
            rec = Recommendation(
                user_id=user_id,
                house_id=house_id,
                score=data['score'],
                reason=data['reason'],
                recommendation_type=recommendation_type
            )
            db.session.add(rec)
    
    db.session.commit()
    
    return [h[0] for h in sorted_houses]

def _calculate_house_similarity(house1, house2):
    score = 0.0
    total = 0.0
    
    if house1.city and house2.city and house1.city == house2.city:
        score += 1.0
    total += 1.0
    
    if house1.district and house2.district and house1.district == house2.district:
        score += 1.0
    total += 1.0
    
    if house1.rooms and house2.rooms:
        room_diff = abs(house1.rooms - house2.rooms)
        if room_diff == 0:
            score += 1.0
        elif room_diff == 1:
            score += 0.5
    total += 1.0
    
    if house1.price and house2.price:
        price_ratio = min(house1.price, house2.price) / max(house1.price, house2.price)
        score += price_ratio
    total += 1.0
    
    if house1.area and house2.area:
        area_ratio = min(house1.area, house2.area) / max(house1.area, house2.area)
        score += area_ratio
    total += 1.0
    
    if house1.house_type and house2.house_type and house1.house_type == house2.house_type:
        score += 1.0
    total += 1.0
    
    if total > 0:
        return score / total
    return 0.0

def _get_viewed_houses(user_id):
    key = f"user:{user_id}:viewed_houses"
    viewed = redis_client.lrange(key, 0, -1)
    return [int(hid.decode()) for hid in viewed] if viewed else []

@intelligent_bp.route('/rent-trend', methods=['GET'])
def get_rent_trend():
    city = request.args.get('city')
    district = request.args.get('district')
    house_type = request.args.get('house_type')
    rooms = request.args.get('rooms', type=int)
    period = request.args.get('period', '6')
    
    query = db.session.query(
        PriceHistory.created_at,
        PriceHistory.house_id,
        PriceHistory.old_price,
        PriceHistory.new_price
    )
    
    if city or district or house_type or rooms:
        query = query.join(House, PriceHistory.house_id == House.id)
        
        if city:
            query = query.filter(House.city == city)
        if district:
            query = query.filter(House.district == district)
        if house_type:
            query = query.filter(House.house_type == house_type)
        if rooms:
            query = query.filter(House.rooms == rooms)
    
    end_date = datetime.now()
    start_date = end_date - timedelta(days=int(period) * 30)
    query = query.filter(PriceHistory.created_at >= start_date)
    
    history = query.order_by(PriceHistory.created_at).all()
    
    if not history:
        houses = House.query.filter(
            House.status.in_([HouseStatus.AVAILABLE, HouseStatus.RENTED])
        )
        if city:
            houses = houses.filter(House.city == city)
        if district:
            houses = houses.filter(House.district == district)
        
        houses = houses.all()
        
        if houses:
            avg_price = sum(h.price for h in houses) / len(houses)
            return jsonify({
                'current_avg_price': round(avg_price, 2),
                'trend_data': [],
                'period': period,
                'city': city,
                'district': district
            }), 200
        
        return jsonify({'error': '暂无数据'}), 404
    
    monthly_data = {}
    for record in history:
        month = record.created_at.strftime('%Y-%m')
        if month not in monthly_data:
            monthly_data[month] = []
        monthly_data[month].append(record.new_price)
    
    trend_data = []
    for month in sorted(monthly_data.keys()):
        prices = monthly_data[month]
        avg_price = sum(prices) / len(prices)
        trend_data.append({
            'month': month,
            'avg_price': round(avg_price, 2),
            'sample_count': len(prices)
        })
    
    current_avg = trend_data[-1]['avg_price'] if trend_data else 0
    previous_avg = trend_data[-2]['avg_price'] if len(trend_data) >= 2 else current_avg
    
    price_change = current_avg - previous_avg
    change_percent = (price_change / previous_avg * 100) if previous_avg > 0 else 0
    
    return jsonify({
        'current_avg_price': round(current_avg, 2),
        'price_change': round(price_change, 2),
        'change_percent': round(change_percent, 2),
        'trend_data': trend_data,
        'period': period,
        'city': city,
        'district': district,
        'house_type': house_type,
        'rooms': rooms
    }), 200

@intelligent_bp.route('/price-prediction', methods=['GET'])
def price_prediction():
    city = request.args.get('city')
    district = request.args.get('district')
    area = request.args.get('area', type=float)
    rooms = request.args.get('rooms', type=int)
    house_type = request.args.get('house_type')
    decoration = request.args.get('decoration')
    
    query = House.query.filter(
        House.status.in_([HouseStatus.AVAILABLE, HouseStatus.RENTED])
    )
    
    if city:
        query = query.filter(House.city == city)
    if district:
        query = query.filter(House.district == district)
    if rooms:
        query = query.filter(House.rooms == rooms)
    if house_type:
        query = query.filter(House.house_type == house_type)
    if decoration:
        query = query.filter(House.decoration == decoration)
    
    similar_houses = query.all()
    
    if not similar_houses:
        return jsonify({'error': '暂无足够数据进行预测'}), 404
    
    prices = [h.price for h in similar_houses]
    areas = [h.area for h in similar_houses if h.area]
    
    avg_price = sum(prices) / len(prices)
    min_price = min(prices)
    max_price = max(prices)
    median_price = sorted(prices)[len(prices) // 2]
    
    predicted_price = avg_price
    
    if area and areas:
        avg_area = sum(areas) / len(areas)
        if avg_area > 0:
            price_per_sqm = avg_price / avg_area
            predicted_price = price_per_sqm * area
    
    factors = {
        'city': city,
        'district': district,
        'area': area,
        'rooms': rooms,
        'house_type': house_type,
        'decoration': decoration
    }
    
    price_range = {
        'low': round(predicted_price * 0.9, 2),
        'mid': round(predicted_price, 2),
        'high': round(predicted_price * 1.1, 2)
    }
    
    return jsonify({
        'predicted_price': round(predicted_price, 2),
        'price_range': price_range,
        'market_stats': {
            'average_price': round(avg_price, 2),
            'median_price': round(median_price, 2),
            'min_price': round(min_price, 2),
            'max_price': round(max_price, 2),
            'sample_count': len(similar_houses)
        },
        'factors': factors
    }), 200

@intelligent_bp.route('/ai-chat', methods=['POST'])
@jwt_required()
def ai_chat():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.get_json()
    message = data.get('message')
    context = data.get('context', [])
    
    if not message:
        return jsonify({'error': '请输入消息内容'}), 400
    
    response = _generate_ai_response(message, context, user_id)
    
    return jsonify({
        'response': response,
        'context': context + [{'role': 'user', 'content': message}, {'role': 'assistant', 'content': response}]
    }), 200

def _generate_ai_response(message, context, user_id):
    message_lower = message.lower()
    
    faq_responses = {
        ('租房', '租房子', '找房'): '您好！我来帮您找房子。您可以通过以下方式找房：\n1. 使用首页搜索功能，输入关键词\n2. 使用地图找房功能，查看周边房源\n3. 设置筛选条件，如价格、户型等\n\n您有什么具体需求吗？比如预算、区域、户型等？',
        
        ('价格', '租金', '多少钱'): '租金价格因地区、房型、装修等因素差异较大。您可以：\n1. 在搜索页面设置价格区间\n2. 查看租金趋势分析了解市场行情\n3. 使用价格预测功能估算合理价格\n\n请问您想了解哪个区域的租金情况？',
        
        ('合同', '签约', '签合同'): '关于租房合同：\n1. 合同由房东发起，双方确认后签署\n2. 支持电子签名，签署后具有法律效力\n3. 合同内容包括租赁期限、租金、押金、双方权利义务等\n\n您有具体的合同问题吗？',
        
        ('预约', '看房', '看房子'): '预约看房流程：\n1. 找到感兴趣的房源，点击"预约看房"\n2. 选择预约日期和时间\n3. 填写联系方式和备注\n4. 等待房东确认\n\n预约成功后，您可以在"我的预约"中查看状态。',
        
        ('支付', '付款', '交租金'): '支付方式：\n1. 微信支付\n2. 余额支付\n3. 银行卡支付\n\n租金支付周期可以选择月付、季付等，具体以合同约定为准。您可以在"我的支付"中查看支付记录。',
        
        ('实名认证', '认证', '验证'): '实名认证流程：\n1. 进入个人中心，点击"实名认证"\n2. 填写真实姓名和身份证号\n3. 上传身份证正反面照片\n4. 等待审核（一般1-2个工作日）\n\n实名认证后才能发布房源或签署合同。',
        
        ('投诉', '举报', '问题'): '遇到问题可以通过以下方式解决：\n1. 在房源详情页或订单页提交投诉\n2. 详细描述问题并上传相关证据\n3. 工作人员会在24小时内处理\n\n您也可以直接联系客服获取帮助。',
        
        ('推荐', '推荐房源', '推荐房子'): '系统会根据您的浏览历史和收藏记录智能推荐房源。您也可以：\n1. 完善个人偏好设置\n2. 多浏览和收藏感兴趣的房源\n3. 查看"智能推荐"页面获取个性化推荐\n\n请问您有什么租房偏好？比如区域、价格、户型等？'
    }
    
    for keywords, response in faq_responses.items():
        for kw in keywords:
            if kw in message_lower:
                return response
    
    default_responses = [
        '感谢您的咨询！我是AI客服助手，随时为您解答租房相关问题。您可以问我关于找房、签约、支付、认证等方面的问题。',
        '您好！很高兴为您服务。请问有什么可以帮助您的？您可以咨询关于租房流程、房源搜索、合同签署、支付方式等问题。',
        '我理解您的问题。让我为您提供一些建议：\n1. 您可以使用搜索功能找到合适的房源\n2. 设置筛选条件可以更快找到心仪的房子\n3. 收藏喜欢的房源方便后续查看\n\n如果您有具体问题，请告诉我更多细节。'
    ]
    
    return random.choice(default_responses)

@intelligent_bp.route('/hot-searches', methods=['GET'])
def get_hot_searches():
    city = request.args.get('city')
    
    cache_key = f"hot_searches:{city or 'all'}"
    cached = redis_client.get(cache_key)
    
    if cached:
        return jsonify({'hot_searches': json.loads(cached)}), 200
    
    hot_keywords = [
        {'keyword': '整租', 'count': 1256},
        {'keyword': '合租', 'count': 892},
        {'keyword': '地铁附近', 'count': 756},
        {'keyword': '精装修', 'count': 643},
        {'keyword': '拎包入住', 'count': 521},
        {'keyword': '两室一厅', 'count': 489},
        {'keyword': '一室一厅', 'count': 423},
        {'keyword': '三室一厅', 'count': 356},
        {'keyword': '押一付一', 'count': 289},
        {'keyword': '短租', 'count': 234}
    ]
    
    redis_client.setex(cache_key, 3600, json.dumps(hot_keywords, ensure_ascii=False))
    
    return jsonify({'hot_searches': hot_keywords}), 200

@intelligent_bp.route('/similar-houses/<int:house_id>', methods=['GET'])
def get_similar_houses(house_id):
    house = House.query.get(house_id)
    
    if not house:
        return jsonify({'error': '房源不存在'}), 404
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    
    query = House.query.filter(
        House.id != house_id,
        House.status == HouseStatus.AVAILABLE,
        House.review_status == VerificationStatus.VERIFIED
    )
    
    if house.city:
        query = query.filter(House.city == house.city)
    
    all_houses = query.all()
    
    scored_houses = []
    for h in all_houses:
        similarity = _calculate_house_similarity(house, h)
        if similarity > 0.3:
            scored_houses.append((h, similarity))
    
    scored_houses.sort(key=lambda x: x[1], reverse=True)
    
    total = len(scored_houses)
    start = (page - 1) * per_page
    end = start + per_page
    paginated = scored_houses[start:end]
    
    result = []
    for h, similarity in paginated:
        house_dict = h.to_dict()
        house_dict['similarity'] = round(similarity, 2)
        result.append(house_dict)
    
    return jsonify({
        'similar_houses': result,
        'total': total,
        'pages': (total + per_page - 1) // per_page,
        'current_page': page
    }), 200

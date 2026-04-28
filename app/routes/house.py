from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime
from app import db
from app.models import House, HouseStatus, VerificationStatus, Favorite, PriceHistory, User
from app.utils.file_upload import FileUploadUtil
from app.utils.map_service import MapService
import json

house_bp = Blueprint('house', __name__)

@house_bp.route('/list', methods=['GET'])
def get_house_list():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    
    query = House.query.filter(
        House.status == HouseStatus.AVAILABLE,
        House.review_status == VerificationStatus.VERIFIED
    )
    
    keyword = request.args.get('keyword')
    if keyword:
        query = query.filter(
            db.or_(
                House.title.contains(keyword),
                House.address.contains(keyword),
                House.description.contains(keyword)
            )
        )
    
    city = request.args.get('city')
    if city:
        query = query.filter(House.city == city)
    
    district = request.args.get('district')
    if district:
        query = query.filter(House.district == district)
    
    min_price = request.args.get('min_price', type=float)
    max_price = request.args.get('max_price', type=float)
    if min_price is not None:
        query = query.filter(House.price >= min_price)
    if max_price is not None:
        query = query.filter(House.price <= max_price)
    
    rooms = request.args.get('rooms', type=int)
    if rooms:
        query = query.filter(House.rooms == rooms)
    
    min_area = request.args.get('min_area', type=float)
    max_area = request.args.get('max_area', type=float)
    if min_area is not None:
        query = query.filter(House.area >= min_area)
    if max_area is not None:
        query = query.filter(House.area <= max_area)
    
    orientation = request.args.get('orientation')
    if orientation:
        query = query.filter(House.orientation == orientation)
    
    decoration = request.args.get('decoration')
    if decoration:
        query = query.filter(House.decoration == decoration)
    
    house_type = request.args.get('house_type')
    if house_type:
        query = query.filter(House.house_type == house_type)
    
    tags = request.args.get('tags')
    if tags:
        tag_list = tags.split(',')
        for tag in tag_list:
            query = query.filter(House.tags.contains(tag))
    
    sort_by = request.args.get('sort_by', 'publish_time')
    sort_order = request.args.get('sort_order', 'desc')
    
    sort_columns = {
        'price': House.price,
        'publish_time': House.publish_time,
        'view_count': House.view_count,
        'rating': House.rating,
        'area': House.area
    }
    
    if sort_by in sort_columns:
        column = sort_columns[sort_by]
        if sort_order == 'asc':
            query = query.order_by(column.asc())
        else:
            query = query.order_by(column.desc())
    
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    houses = []
    for h in pagination.items:
        house_dict = h.to_dict()
        house_dict['landlord_name'] = h.landlord.nickname if h.landlord else None
        house_dict['landlord_avatar'] = h.landlord.avatar if h.landlord else None
        houses.append(house_dict)
    
    return jsonify({
        'houses': houses,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page,
        'per_page': per_page
    }), 200

@house_bp.route('/map-search', methods=['GET'])
def map_search():
    latitude = request.args.get('latitude', type=float)
    longitude = request.args.get('longitude', type=float)
    radius = request.args.get('radius', 5.0, type=float)
    
    if latitude is None or longitude is None:
        return jsonify({'error': '请提供经纬度坐标'}), 400
    
    query = House.query.filter(
        House.status == HouseStatus.AVAILABLE,
        House.review_status == VerificationStatus.VERIFIED,
        House.latitude.isnot(None),
        House.longitude.isnot(None)
    )
    
    min_price = request.args.get('min_price', type=float)
    max_price = request.args.get('max_price', type=float)
    if min_price is not None:
        query = query.filter(House.price >= min_price)
    if max_price is not None:
        query = query.filter(House.price <= max_price)
    
    rooms = request.args.get('rooms', type=int)
    if rooms:
        query = query.filter(House.rooms == rooms)
    
    houses = query.all()
    
    nearby_houses = MapService.get_nearby_houses(houses, latitude, longitude, radius)
    
    return jsonify({
        'houses': nearby_houses,
        'center': {'latitude': latitude, 'longitude': longitude},
        'radius': radius
    }), 200

@house_bp.route('/<int:house_id>', methods=['GET'])
def get_house_detail(house_id):
    house = House.query.get(house_id)
    
    if not house:
        return jsonify({'error': '房源不存在'}), 404
    
    house.view_count += 1
    db.session.commit()
    
    house_dict = house.to_dict()
    
    if house.landlord:
        house_dict['landlord'] = {
            'id': house.landlord.id,
            'nickname': house.landlord.nickname,
            'avatar': house.landlord.avatar,
            'is_verified': house.landlord.verification_status == VerificationStatus.VERIFIED,
            'credit_score': house.landlord.credit_score
        }
    
    return jsonify({'house': house_dict}), 200

@house_bp.route('', methods=['POST'])
@jwt_required()
def create_house():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    data = request.form.to_dict() if request.form else {}
    
    required_fields = ['title', 'address', 'price', 'area', 'rooms']
    for field in required_fields:
        if field not in data:
            return jsonify({'error': f'缺少必要字段: {field}'}), 400
    
    house = House(
        landlord_id=user_id,
        title=data.get('title'),
        description=data.get('description'),
        price=float(data.get('price', 0)),
        price_unit=data.get('price_unit', 'month'),
        area=float(data.get('area', 0)),
        rooms=int(data.get('rooms', 0)),
        bathrooms=int(data.get('bathrooms', 0) if data.get('bathrooms') else 0),
        floor=int(data.get('floor', 0) if data.get('floor') else 0),
        total_floors=int(data.get('total_floors', 0) if data.get('total_floors') else 0),
        orientation=data.get('orientation'),
        decoration=data.get('decoration'),
        house_type=data.get('house_type'),
        province=data.get('province'),
        city=data.get('city'),
        district=data.get('district'),
        address=data.get('address'),
        facilities=data.get('facilities'),
        tags=data.get('tags'),
        status=HouseStatus.UNDER_REVIEW,
        review_status=VerificationStatus.PENDING
    )
    
    address = data.get('address')
    city = data.get('city')
    if address:
        lat, lng = MapService.geocode(address, city)
        if lat and lng:
            house.latitude = lat
            house.longitude = lng
    
    if 'main_image' in request.files:
        main_image = FileUploadUtil.save_file(request.files['main_image'], 'images')
        if main_image:
            house.main_image = main_image
    
    if 'images' in request.files:
        images = FileUploadUtil.save_multiple_files(request.files.getlist('images'), 'images')
        if images:
            house.images = json.dumps(images, ensure_ascii=False)
    
    if 'vr_url' in request.files:
        vr_file = request.files['vr_url']
        if vr_file.filename:
            vr_path = FileUploadUtil.save_file(vr_file, 'vr')
            if vr_path:
                house.vr_url = vr_path
    
    db.session.add(house)
    db.session.commit()
    
    return jsonify({
        'message': '房源发布成功，请等待审核',
        'house_id': house.id,
        'status': house.status.value
    }), 201

@house_bp.route('/<int:house_id>', methods=['PUT'])
@jwt_required()
def update_house(house_id):
    user_id = get_jwt_identity()
    house = House.query.get(house_id)
    
    if not house:
        return jsonify({'error': '房源不存在'}), 404
    
    if house.landlord_id != user_id:
        return jsonify({'error': '无权修改此房源'}), 403
    
    data = request.form.to_dict() if request.form else {}
    
    allowed_fields = [
        'title', 'description', 'price', 'price_unit', 'area',
        'rooms', 'bathrooms', 'floor', 'total_floors', 'orientation',
        'decoration', 'house_type', 'province', 'city', 'district',
        'address', 'facilities', 'tags'
    ]
    
    for field in allowed_fields:
        if field in data:
            if field == 'price' or field == 'area':
                setattr(house, field, float(data[field]))
            elif field in ['rooms', 'bathrooms', 'floor', 'total_floors']:
                setattr(house, field, int(data[field]))
            else:
                setattr(house, field, data[field])
    
    if 'price' in data and float(data['price']) != house.price:
        price_history = PriceHistory(
            house_id=house.id,
            old_price=house.price,
            new_price=float(data['price']),
            change_reason='房东修改价格'
        )
        db.session.add(price_history)
    
    if 'address' in data:
        address = data.get('address')
        city = data.get('city', house.city)
        lat, lng = MapService.geocode(address, city)
        if lat and lng:
            house.latitude = lat
            house.longitude = lng
    
    if 'main_image' in request.files:
        main_image = FileUploadUtil.save_file(request.files['main_image'], 'images')
        if main_image:
            if house.main_image:
                FileUploadUtil.delete_file(house.main_image)
            house.main_image = main_image
    
    if 'images' in request.files:
        new_images = FileUploadUtil.save_multiple_files(request.files.getlist('images'), 'images')
        if new_images:
            if house.images:
                old_images = json.loads(house.images)
                for img in old_images:
                    FileUploadUtil.delete_file(img)
            house.images = json.dumps(new_images, ensure_ascii=False)
    
    house.status = HouseStatus.UNDER_REVIEW
    house.review_status = VerificationStatus.PENDING
    house.updated_at = datetime.utcnow()
    
    db.session.commit()
    
    return jsonify({
        'message': '房源更新成功，请重新审核',
        'house': house.to_dict()
    }), 200

@house_bp.route('/<int:house_id>', methods=['DELETE'])
@jwt_required()
def delete_house(house_id):
    user_id = get_jwt_identity()
    house = House.query.get(house_id)
    
    if not house:
        return jsonify({'error': '房源不存在'}), 404
    
    if house.landlord_id != user_id:
        return jsonify({'error': '无权删除此房源'}), 403
    
    if house.status == HouseStatus.RENTED:
        return jsonify({'error': '已出租的房源无法删除'}), 400
    
    if house.main_image:
        FileUploadUtil.delete_file(house.main_image)
    
    if house.images:
        images = json.loads(house.images)
        for img in images:
            FileUploadUtil.delete_file(img)
    
    Favorite.query.filter_by(house_id=house_id).delete()
    
    db.session.delete(house)
    db.session.commit()
    
    return jsonify({'message': '房源删除成功'}), 200

@house_bp.route('/<int:house_id>/price-history', methods=['GET'])
def get_price_history(house_id):
    house = House.query.get(house_id)
    
    if not house:
        return jsonify({'error': '房源不存在'}), 404
    
    history = PriceHistory.query.filter_by(house_id=house_id).order_by(PriceHistory.created_at.desc()).all()
    
    return jsonify({
        'current_price': house.price,
        'price_history': [h.to_dict() for h in history]
    }), 200

@house_bp.route('/filters', methods=['GET'])
def get_filters():
    query = House.query.filter(
        House.status == HouseStatus.AVAILABLE,
        House.review_status == VerificationStatus.VERIFIED
    )
    
    cities = db.session.query(House.city).distinct().all()
    cities = [c[0] for c in cities if c[0]]
    
    districts = db.session.query(House.district).distinct().all()
    districts = [d[0] for d in districts if d[0]]
    
    rooms = db.session.query(House.rooms).distinct().all()
    rooms = sorted([r[0] for r in rooms if r[0]])
    
    decorations = db.session.query(House.decoration).distinct().all()
    decorations = [d[0] for d in decorations if d[0]]
    
    orientations = db.session.query(House.orientation).distinct().all()
    orientations = [o[0] for o in orientations if o[0]]
    
    house_types = db.session.query(House.house_type).distinct().all()
    house_types = [t[0] for t in house_types if t[0]]
    
    return jsonify({
        'cities': cities,
        'districts': districts,
        'rooms': rooms,
        'decorations': decorations,
        'orientations': orientations,
        'house_types': house_types,
        'price_ranges': [
            {'min': 0, 'max': 1000, 'label': '1000元以下'},
            {'min': 1000, 'max': 2000, 'label': '1000-2000元'},
            {'min': 2000, 'max': 3000, 'label': '2000-3000元'},
            {'min': 3000, 'max': 5000, 'label': '3000-5000元'},
            {'min': 5000, 'max': None, 'label': '5000元以上'}
        ],
        'area_ranges': [
            {'min': 0, 'max': 50, 'label': '50㎡以下'},
            {'min': 50, 'max': 80, 'label': '50-80㎡'},
            {'min': 80, 'max': 120, 'label': '80-120㎡'},
            {'min': 120, 'max': None, 'label': '120㎡以上'}
        ]
    }), 200

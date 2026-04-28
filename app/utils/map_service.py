import requests
from flask import current_app
from math import radians, sin, cos, sqrt, atan2

class MapService:
    @staticmethod
    def geocode(address, city=None):
        api_key = current_app.config.get('MAP_API_KEY', '')
        if not api_key:
            return None, None
        
        url = f"https://restapi.amap.com/v3/geocode/geo"
        params = {
            'key': api_key,
            'address': address,
            'city': city or ''
        }
        
        try:
            response = requests.get(url, params=params, timeout=10)
            data = response.json()
            
            if data.get('status') == '1' and data.get('geocodes'):
                location = data['geocodes'][0].get('location', '').split(',')
                if len(location) == 2:
                    return float(location[1]), float(location[0])
        except Exception as e:
            print(f"Geocode error: {e}")
        
        return None, None
    
    @staticmethod
    def reverse_geocode(latitude, longitude):
        api_key = current_app.config.get('MAP_API_KEY', '')
        if not api_key:
            return None
        
        url = f"https://restapi.amap.com/v3/geocode/regeo"
        params = {
            'key': api_key,
            'location': f"{longitude},{latitude}"
        }
        
        try:
            response = requests.get(url, params=params, timeout=10)
            data = response.json()
            
            if data.get('status') == '1' and data.get('regeocode'):
                return data['regeocode'].get('formatted_address')
        except Exception as e:
            print(f"Reverse geocode error: {e}")
        
        return None
    
    @staticmethod
    def calculate_distance(lat1, lon1, lat2, lon2):
        R = 6371.0
        
        lat1_rad = radians(lat1)
        lon1_rad = radians(lon1)
        lat2_rad = radians(lat2)
        lon2_rad = radians(lon2)
        
        dlon = lon2_rad - lon1_rad
        dlat = lat2_rad - lat1_rad
        
        a = sin(dlat / 2)**2 + cos(lat1_rad) * cos(lat2_rad) * sin(dlon / 2)**2
        c = 2 * atan2(sqrt(a), sqrt(1 - a))
        
        distance = R * c
        
        return distance
    
    @staticmethod
    def get_nearby_houses(houses, latitude, longitude, radius=5.0):
        nearby = []
        for house in houses:
            if house.latitude and house.longitude:
                distance = MapService.calculate_distance(
                    latitude, longitude,
                    house.latitude, house.longitude
                )
                if distance <= radius:
                    house_dict = house.to_dict()
                    house_dict['distance'] = round(distance, 2)
                    nearby.append(house_dict)
        
        return sorted(nearby, key=lambda x: x['distance'])

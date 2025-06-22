import requests
import json
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import pytz
import os
from geopy.geocoders import Nominatim
from timezonefinder import TimezoneFinder


class WeatherAssistant:
    def __init__(self, api_key, cache_file="weather_cache.json"):
        self.api_key = api_key
        self.cache_file = cache_file
        self.geolocator = Nominatim(user_agent="weather_assistant")
        self.cache = {}
        self.load_cache()
        
        
    def load_cache(self):
        """Загрузка кэша из файла"""
        if os.path.exists(self.cache_file):
            with open(self.cache_file) as f:
                self.cache = json.load(f)

    def save_cache(self):
        """Сохранение кэша в файл"""
        with open(self.cache_file, "w") as f:
            json.dump(self.cache, f, indent=2)
    
    def get_location_coords(self, location_name):
        """Получение координат по названию места"""
        if location_name in self.cache.get("locations", {}):
            return self.cache["locations"][location_name]
        
        location = self.geolocator.geocode(location_name)
        if not location:
            raise ValueError(f"Место '{location_name}' не найдено")
        
        coords = (location.latitude, location.longitude)
        
        # Кэшируем результат
        if "locations" not in self.cache:
            self.cache["locations"] = {}
        self.cache["locations"][location_name] = coords
        self.save_cache()
        
        return coords

    def get_timezone(self, lat, lon):
        """Получение временной зоны по координатам"""
        tf = TimezoneFinder()
        return tf.timezone_at(lat=lat, lng=lon)
    
    def get_current_weather(self, location_name):
        """Получение текущей погоды"""
        # Проверка кэша
        cache_key = f"current_{location_name}"
        if cache_key in self.cache:
            cached_data = self.cache[cache_key]
            if datetime.now() - datetime.fromisoformat(cached_data["timestamp"]) < timedelta(minutes=10):
                return cached_data["data"]
        
        # Получение координат
        lat, lon = self.get_location_coords(location_name)
        
        # Запрос к OpenWeatherMap API
        url = f"https://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid={self.api_key}&units=metric&lang=ru"
        response = requests.get(url)
        data = response.json()
        
        if response.status_code != 200:
            raise Exception(f"Ошибка API: {data.get('message', 'Неизвестная ошибка')}")
        
        # Обработка данных
        timezone = self.get_timezone(lat, lon)
        local_tz = pytz.timezone(timezone)
        current_time = datetime.now(local_tz)
        
        weather_data = {
            "location": location_name,
            "temperature": data["main"]["temp"],
            "feels_like": data["main"]["feels_like"],
            "humidity": data["main"]["humidity"],
            "pressure": data["main"]["pressure"],
            "wind_speed": data["wind"]["speed"],
            "wind_direction": self.deg_to_direction(data["wind"].get("deg", 0)),
            "weather": data["weather"][0]["description"].capitalize(),
            "icon": data["weather"][0]["icon"],
            "sunrise": datetime.fromtimestamp(data["sys"]["sunrise"], tz=local_tz).strftime("%H:%M"),
            "sunset": datetime.fromtimestamp(data["sys"]["sunset"], tz=local_tz).strftime("%H:%M"),
            "time": current_time.strftime("%Y-%m-%d %H:%M"),
            "timezone": timezone
        }
        
        # Сохранение в кэш
        self.cache[cache_key] = {
            "timestamp": datetime.now().isoformat(),
            "data": weather_data
        }
        self.save_cache()
        
        return weather_data
    
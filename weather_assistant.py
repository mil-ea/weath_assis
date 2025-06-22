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
    
    def get_weather_forecast(self, location_name, days=5):
        """Получение прогноза погоды"""
        cache_key = f"forecast_{location_name}_{days}"
        if cache_key in self.cache:
            cached_data = self.cache[cache_key]
            if datetime.now() - datetime.fromisoformat(cached_data["timestamp"]) < timedelta(hours=1):
                return cached_data["data"]
        
        # Получение координат
        lat, lon = self.get_location_coords(location_name)
        
        # Запрос к API
        url = f"https://api.openweathermap.org/data/2.5/forecast?lat={lat}&lon={lon}&appid={self.api_key}&units=metric&lang=ru&cnt={days*8}"
        response = requests.get(url)
        data = response.json()
        
        if response.status_code != 200:
            raise Exception(f"Ошибка API: {data.get('message', 'Неизвестная ошибка')}")
        
        # Обработка данных
        timezone = self.get_timezone(lat, lon)
        local_tz = pytz.timezone(timezone)
        
        # Группировка по дням
        daily_data = {}
        for item in data["list"]:
            dt = datetime.fromtimestamp(item["dt"], tz=local_tz)
            date_str = dt.strftime("%Y-%m-%d")
            time_str = dt.strftime("%H:%M")
            
            if date_str not in daily_data:
                daily_data[date_str] = {
                    "min_temp": float('inf'),
                    "max_temp": float('-inf'),
                    "conditions": [],
                    "hours": {}
                }
            
            temp = item["main"]["temp"]
            if temp < daily_data[date_str]["min_temp"]:
                daily_data[date_str]["min_temp"] = temp
            if temp > daily_data[date_str]["max_temp"]:
                daily_data[date_str]["max_temp"] = temp
            
            condition = {
                "time": time_str,
                "temp": temp,
                "feels_like": item["main"]["feels_like"],
                "humidity": item["main"]["humidity"],
                "weather": item["weather"][0]["description"].capitalize(),
                "icon": item["weather"][0]["icon"],
                "wind_speed": item["wind"]["speed"]
            }
            
            daily_data[date_str]["conditions"].append(item["weather"][0]["description"])
            daily_data[date_str]["hours"][time_str] = condition
        
        # Определение преобладающего состояния для дня
        for date, day_data in daily_data.items():
            if day_data["conditions"]:
                # Находим наиболее частое состояние
                weather_counter = {}
                for condition in day_data["conditions"]:
                    weather_counter[condition] = weather_counter.get(condition, 0) + 1
                main_condition = max(weather_counter, key=weather_counter.get)
                day_data["main_condition"] = main_condition
            else:
                day_data["main_condition"] = "Неизвестно"
            
            del day_data["conditions"]
        
        # Сохранение в кэш
        self.cache[cache_key] = {
            "timestamp": datetime.now().isoformat(),
            "data": daily_data
        }
        self.save_cache()
        
        return daily_data

    ude": lat,
            "longitude": lon,
            "start_date": start_date,
            "end_date": end_date,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
            "timezone": "auto"
        }
        
        response = requests.get(url, params=params)
        data = response.json()
        
        if "error" in data:
            raise Exception(f"Ошибка API: {data['reason']}")
        
        # Обработка данных
        historical_data = {}
        for i in range(len(data["daily"]["time"])):
            date = data["daily"]["time"][i]
            historical_data[date] = {
                "max_temp": data["daily"]["temperature_2m_max"][i],
                "min_temp": data["daily"]["temperature_2m_min"][i],
                "precipitation": data["daily"]["precipitation_sum"][i]
            }
        
        # Сохранение в кэш
        self.cache[cache_key] = historical_data
        self.save_cache()
        
        return historical_data
    
    def analyze_weather_trends(self, location_name, years=5):
        """Анализ погодных тенденций за несколько лет"""
        end_date = datetime.now()
        start_date = end_date - timedelta(days=365 * years)
        
        # Получение исторических данных
        historical_data = self.get_historical_weather(
            location_name,
            start_date.strftime("%Y-%m-%d"),
            end_date.strftime("%Y-%m-%d")
        )
        
        if not historical_data:
            return {}
        
        # Создание DataFrame для анализа
        df = pd.DataFrame.from_dict(historical_data, orient="index")
        df.index = pd.to_datetime(df.index)
        
        # Анализ тенденций
        monthly_avg = df.resample('M').mean()
        yearly_avg = df.resample('Y').mean()
        
        # Расчет изменений
        trends = {
            "monthly_avg": monthly_avg.to_dict(),
            "yearly_avg": yearly_avg.to_dict(),
            "yearly_change": {},
            "precipitation_change": {}
        }
        
        # Изменения по годам
        for column in ["max_temp", "min_temp"]:
            first_year = yearly_avg[column].iloc[0]
            last_year = yearly_avg[column].iloc[-1]
            trends["yearly_change"][column] = {
                "change": last_year - first_year,
                "percent_change": ((last_year - first_year) / first_year * 100) if first_year != 0 else 0
            }
        
        # Анализ осадков
        yearly_precipitation = df["precipitation"].resample('Y').sum()
        first_year_precip = yearly_precipitation.iloc[0]
        last_year_precip = yearly_precipitation.iloc[-1]
        trends["precipitation_change"] = {
            "change": last_year_precip - first_year_precip,
            "percent_change": ((last_year_precip - first_year_precip) / first_year_precip * 100) if first_year_precip != 0 else 0
        }
        
        return trends

    def deg_to_direction(self, deg):
        """Преобразование градусов в направление ветра"""
        if deg is None:
            return "Неизвестно"
        directions = ["С", "СВ", "В", "ЮВ", "Ю", "ЮЗ", "З", "СЗ"]
        index = round(deg / 45) % 8
        return directions[index]
    
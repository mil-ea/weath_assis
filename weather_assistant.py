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
    
    def plot_forecast(self, forecast_data):
        """Визуализация прогноза погоды"""
        if not forecast_data:
            print("Нет данных для визуализации")
            return
        
        dates = sorted(forecast_data.keys())
        min_temps = [forecast_data[date]["min_temp"] for date in dates]
        max_temps = [forecast_data[date]["max_temp"] for date in dates]
        conditions = [forecast_data[date]["main_condition"] for date in dates]
        
        plt.figure(figsize=(12, 6))
        
        # График температур
        plt.plot(dates, max_temps, 'ro-', label='Макс. темп.')
        plt.plot(dates, min_temps, 'bo-', label='Мин. темп.')
        plt.fill_between(dates, min_temps, max_temps, color='lightblue', alpha=0.3)
        
        # Добавление подписей
        for i, (date, cond) in enumerate(zip(dates, conditions)):
            plt.annotate(cond, (date, max_temps[i]), textcoords="offset points", xytext=(0,10), 
                         ha='center', fontsize=9, bbox=dict(boxstyle="round,pad=0.3", fc="white", alpha=0.7))
        
        plt.title('Прогноз погоды')
        plt.xlabel('Дата')
        plt.ylabel('Температура (°C)')
        plt.legend()
        plt.xticks(rotation=45)
        plt.grid(True, linestyle='--', alpha=0.7)
        plt.tight_layout()
        plt.show()
    
    def plot_historical_trends(self, trends, location_name):
        """Визуализация погодных тенденций"""
        if not trends or "monthly_avg" not in trends:
            print("Нет данных для визуализации")
            return
        
        # Подготовка данных
        monthly_avg = trends["monthly_avg"]
        dates = sorted(monthly_avg["max_temp"].keys())
        max_temps = [monthly_avg["max_temp"][d] for d in dates]
        min_temps = [monthly_avg["min_temp"][d] for d in dates]
        
        # График месячных средних
        plt.figure(figsize=(14, 8))
        
        plt.subplot(2, 1, 1)
        plt.plot(dates, max_temps, 'r-', label='Средний максимум')
        plt.plot(dates, min_temps, 'b-', label='Средний минимум')
        plt.fill_between(dates, min_temps, max_temps, color='lightblue', alpha=0.3)
        
        plt.title(f'Исторические температурные тенденции ({location_name})')
        plt.ylabel('Температура (°C)')
        plt.legend()
        plt.grid(True, linestyle='--', alpha=0.7)
        plt.xticks(rotation=45)
        
        # График осадков
        if "precipitation" in monthly_avg:
            precip = [monthly_avg["precipitation"][d] for d in dates]
            
            plt.subplot(2, 1, 2)
            plt.bar(dates, precip, color='blue', alpha=0.5, label='Осадки')
            plt.title('Среднемесячные осадки')
            plt.xlabel('Дата')
            plt.ylabel('Осадки (мм)')
            plt.legend()
            plt.grid(True, linestyle='--', alpha=0.7)
            plt.xticks(rotation=45)
        
        plt.tight_layout()
        plt.show()


# Пример использования
if __name__ == "__main__":
    # Замените YOUR_API_KEY на реальный ключ OpenWeatherMap
    api_key = "YOUR_API_KEY"
    
    # Инициализация погодного ассистента
    assistant = WeatherAssistant(api_key)
    
    # Получение текущей погоды
    location = "Москва"
    current_weather = assistant.get_current_weather(location)
    
    print(f"\nТекущая погода в {location}:")
    print(f"Температура: {current_weather['temperature']}°C (ощущается как {current_weather['feels_like']}°C)")
    print(f"Погодные условия: {current_weather['weather']}")
    print(f"Влажность: {current_weather['humidity']}%")
    print(f"Ветер: {current_weather['wind_speed']} м/с, направление: {current_weather['wind_direction']}")
    print(f"Рассвет: {current_weather['sunrise']}, Закат: {current_weather['sunset']}")
    
    # Получение прогноза
    forecast = assistant.get_weather_forecast(location, days=5)
    print("\nПрогноз на 5 дней:")
    for date, data in forecast.items():
        print(f"\n{date}:")
        print(f"  Мин: {data['min_temp']:.1f}°C, Макс: {data['max_temp']:.1f}°C")
        print(f"  Погода: {data['main_condition']}")
        print("  Почасовой прогноз:")
        for time, hour_data in data['hours'].items():
            if int(time.split(':')[0]) % 3 == 0:  # Показываем каждые 3 часа
                print(f"    {time}: {hour_data['temp']}°C, {hour_data['weather']}")
    
    # Визуализация прогноза
    assistant.plot_forecast(forecast)
    
    # Анализ исторических данных
    historical = assistant.get_historical_weather(location, "2022-01-01", "2022-12-31")
    if historical:
        print(f"\nИсторические данные за 2022 год:")
        # Выводим по одному дню в месяц
        for month in range(1, 13):
            date_key = f"2022-{month:02d}-15"
            if date_key in historical:
                data = historical[date_key]
                print(f"  {date_key}: Макс {data['max_temp']}°C, Мин {data['min_temp']}°C, Осадки {data['precipitation']}мм")
    
    # Анализ тенденций
    trends = assistant.analyze_weather_trends(location, years=5)
    if trends:
        temp_change = trends["yearly_change"]["max_temp"]
        precip_change = trends["precipitation_change"]
        
        print("\nАнализ температурных тенденций за 5 лет:")
        print(f"  Изменение средней максимальной температуры: {temp_change['change']:.2f}°C ({temp_change['percent_change']:.1f}%)")
        print(f"  Изменение количества осадков: {precip_change['change']:.2f}мм ({precip_change['percent_change']:.1f}%)")
        
        # Визуализация тенденций
        assistant.plot_historical_trends(trends, location)  
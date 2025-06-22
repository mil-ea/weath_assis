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
    
    
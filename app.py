from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from pymongo import MongoClient
import random
from bson.objectid import ObjectId
from datetime import datetime
import os

app = Flask(__name__)
app.secret_key = 'super_secret_hackathon_key'

# MongoDB Configuration
client = MongoClient('mongodb://localhost:27017/')
db = client['weather_alerts_db']
users_collection = db['users']
alerts_collection = db['alerts']
notifications_collection = db['notifications']

import requests

# Weather Tips & News (Mock data for value)
WEATHER_TIPS = [
    {"title": "Heatwave Safety", "content": "Stay hydrated and avoid direct sunlight during peak hours (11 AM - 4 PM).", "icon": "fa-sun"},
    {"title": "Storm Preparation", "content": "Keep emergency kits ready and ensure all electronic devices are fully charged.", "icon": "fa-bolt"},
    {"title": "Flash Flood Alert", "content": "Never drive through flooded roads. Turn around, don't drown!", "icon": "fa-water"},
    {"title": "UV Protection", "content": "Even on cloudy days, UV rays can be strong. Wear sunscreen!", "icon": "fa-umbrella-beach"}
]

# Real Weather Data Fetcher
def get_weather(city):
    try:
        # Using wttr.in which is free and doesn't require an API key
        response = requests.get(f"https://wttr.in/{city}?format=j1")
        if response.status_code == 200:
            data = response.json()
            current = data['current_condition'][0]
            area = data['nearest_area'][0]
            forecast = data['weather'] # 3-day forecast
            
            # Map wttr.in weather codes/descriptions to Font Awesome icons
            # This is a simplified mapping
            icon_map = {
                'Clear': 'fa-sun',
                'Sunny': 'fa-sun',
                'Partly cloudy': 'fa-cloud-sun',
                'Cloudy': 'fa-cloud',
                'Overcast': 'fa-cloud',
                'Mist': 'fa-smog',
                'Fog': 'fa-smog',
                'Patchy rain nearby': 'fa-cloud-showers-heavy',
                'Light rain': 'fa-cloud-rain',
                'Moderate rain': 'fa-cloud-showers-heavy',
                'Heavy rain': 'fa-cloud-showers-heavy',
                'Thundery outbreaks nearby': 'fa-bolt',
            }
            
            weather_data = {
                'city': area['areaName'][0]['value'],
                'country': area['country'][0]['value'],
                'temperature': int(current['temp_C']),
                'condition': current['weatherDesc'][0]['value'],
                'humidity': int(current['humidity']),
                'wind_speed': current['windspeedKmph'],
                'feels_like': current['FeelsLikeC'],
                'uv_index': current['uvIndex'],
                'visibility': current['visibility'],
                'icon': icon_map.get(current['weatherDesc'][0]['value'], 'fa-cloud'),
                'forecast': [],
                'hourly': []
            }
            
            # Process hourly data for the current day (8 intervals of 3 hours)
            for hour_data in forecast[0]['hourly']:
                # Format time (e.g., "300" -> "03:00")
                time_str = hour_data['time']
                if time_str == '0': time_str = '00:00'
                elif len(time_str) == 3: time_str = f'0{time_str[0]}:00'
                else: time_str = f'{time_str[:2]}:00'
                
                weather_data['hourly'].append({
                    'time': time_str,
                    'temp': int(hour_data['tempC'])
                })
            
            # Process forecast for next 3 days
            for day in forecast:
                weather_data['forecast'].append({
                    'date': day['date'],
                    'max_temp': day['maxtempC'],
                    'min_temp': day['mintempC'],
                    'condition': day['hourly'][4]['weatherDesc'][0]['value'], # Midday condition
                    'icon': icon_map.get(day['hourly'][4]['weatherDesc'][0]['value'], 'fa-cloud')
                })
                
            return weather_data
    except Exception as e:
        print(f"Error fetching weather: {e}")
    
    # Fallback mock data if API fails
    return {
        'city': city,
        'country': 'Unknown',
        'temperature': 0,
        'condition': 'N/A',
        'humidity': 0,
        'wind_speed': '0',
        'feels_like': '0',
        'uv_index': '0',
        'visibility': '0',
        'icon': 'fa-question',
        'forecast': []
    }

@app.route('/')
def index():
    city = request.args.get('city', 'London')  # Default city
    weather = get_weather(city)
    return render_template('index.html', weather=weather, tips=WEATHER_TIPS)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')

        if users_collection.find_one({'email': email}):
            flash('Email already exists.', 'danger')
            return redirect(url_for('register'))

        hashed_password = generate_password_hash(password)
        users_collection.insert_one({'name': name, 'email': email, 'password': hashed_password})
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('auth.html', action='register')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        user = users_collection.find_one({'email': email})
        if user and check_password_hash(user['password'], password):
            session['user_id'] = str(user['_id'])
            session['user_name'] = user['name']
            flash('Logged in successfully.', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password.', 'danger')
    return render_template('auth.html', action='login')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('user_name', None)
    flash('Logged out successfully.', 'success')
    return redirect(url_for('index'))

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        flash('Please log in to access the dashboard.', 'warning')
        return redirect(url_for('login'))
    
    alerts = list(alerts_collection.find({'user_id': session['user_id']}))
    notifications = list(notifications_collection.find({'user_id': session['user_id']}).sort('timestamp', -1))
    
    return render_template('dashboard.html', alerts=alerts, notifications=notifications)

@app.route('/add_alert', methods=['POST'])
def add_alert():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    city = request.form.get('city')
    condition = request.form.get('condition') # e.g., 'Rain', 'Storm'
    temp_threshold = request.form.get('temp_threshold') # e.g., > 35
    
    alerts_collection.insert_one({
        'user_id': session['user_id'],
        'city': city,
        'condition': condition,
        'temp_threshold': int(temp_threshold) if temp_threshold else None
    })
    flash('Alert rule added successfully!', 'success')
    return redirect(url_for('dashboard'))

@app.route('/delete_alert/<alert_id>')
def delete_alert(alert_id):
    if 'user_id' in session:
        alerts_collection.delete_one({'_id': ObjectId(alert_id), 'user_id': session['user_id']})
        flash('Alert deleted.', 'info')
    return redirect(url_for('dashboard'))

@app.route('/delete_notification/<notification_id>')
def delete_notification(notification_id):
    if 'user_id' in session:
        notifications_collection.delete_one({'_id': ObjectId(notification_id), 'user_id': session['user_id']})
    return redirect(url_for('dashboard'))

@app.route('/clear_notifications')
def clear_notifications():
    if 'user_id' in session:
        notifications_collection.delete_many({'user_id': session['user_id']})
        flash('Notification history cleared.', 'info')
    return redirect(url_for('dashboard'))

@app.route('/simulate')
def simulate():
    """Simulates weather changes and triggers notifications for current user's alerts."""
    if 'user_id' not in session:
        return redirect(url_for('login'))
        
    user_alerts = list(alerts_collection.find({'user_id': session['user_id']}))
    triggered = 0
    
    for alert in user_alerts:
        current_weather = get_weather(alert['city'])
        trigger_reason = []
        
        if alert.get('condition') and alert['condition'].lower() == current_weather['condition'].lower():
            trigger_reason.append(f"Condition is {current_weather['condition']}")
            
        if alert.get('temp_threshold') and current_weather['temperature'] >= alert['temp_threshold']:
            trigger_reason.append(f"Temperature reached {current_weather['temperature']}°C")
            
        if trigger_reason:
            notifications_collection.insert_one({
                'user_id': session['user_id'],
                'message': f"Alert for {alert['city']}: {', '.join(trigger_reason)}",
                'timestamp': datetime.now()
            })
            triggered += 1
            
    flash(f"Simulation completed. {triggered} alerts triggered.", "success")
    return redirect(url_for('dashboard'))

if __name__ == '__main__':
    app.run(debug=True, port=5000)

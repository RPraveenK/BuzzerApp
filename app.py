# app.py (Flask Backend)
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import sqlite3
import time
from datetime import datetime
import pytz
import hashlib
from pathlib import Path

app = Flask(__name__)
app.secret_key = 'your-secret-key-here'  # Change this to a secure random key

# Database setup (same as your original)
def init_db():
    db_path = Path("buzzer.db")
    conn = sqlite3.connect(db_path, check_same_thread=False)
    c = conn.cursor()
    
    # Create tables if they don't exist
    c.execute('''CREATE TABLE IF NOT EXISTS buzzer_presses
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT NOT NULL,
                  user_id TEXT NOT NULL,
                  timestamp TEXT NOT NULL,
                  press_time REAL NOT NULL)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS participants
                 (user_id TEXT PRIMARY KEY,
                  name TEXT NOT NULL)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS system_state
                 (key TEXT PRIMARY KEY,
                  value TEXT NOT NULL)''')
    
    # Initialize system state if not exists
    c.execute("SELECT COUNT(*) FROM system_state WHERE key = 'buzzer_active'")
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO system_state VALUES ('buzzer_active', 'True')")
    
    conn.commit()
    return conn

# Initialize database
db_conn = init_db()

# Admin credentials
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD_HASH = hashlib.sha256("admin123".encode()).hexdigest()

# Helper functions (same as your original)
def verify_admin(username, password):
    password_hash = hashlib.sha256(password.encode()).hexdigest()
    return username == ADMIN_USERNAME and password_hash == ADMIN_PASSWORD_HASH

def get_buzzer_state():
    c = db_conn.cursor()
    c.execute("SELECT value FROM system_state WHERE key = 'buzzer_active'")
    result = c.fetchone()
    return result[0] == 'True' if result else True

def set_buzzer_state(active):
    c = db_conn.cursor()
    c.execute("UPDATE system_state SET value = ? WHERE key = 'buzzer_active'", 
              ('True' if active else 'False',))
    db_conn.commit()

def get_buzzer_presses():
    c = db_conn.cursor()
    c.execute("SELECT name, user_id, timestamp, press_time FROM buzzer_presses ORDER BY press_time")
    return [{'name': row[0], 'user_id': row[1], 'timestamp': row[2], 'time': row[3]} for row in c.fetchall()]

def add_buzzer_press(user_id, name, timestamp, press_time):
    c = db_conn.cursor()
    # Check if user has already pressed the buzzer
    c.execute("SELECT COUNT(*) FROM buzzer_presses WHERE user_id = ?", (user_id,))
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO buzzer_presses (name, user_id, timestamp, press_time) VALUES (?, ?, ?, ?)",
                  (name, user_id, timestamp, press_time))
        db_conn.commit()
        return True
    return False

def reset_buzzer_db():
    c = db_conn.cursor()
    c.execute("DELETE FROM buzzer_presses")
    db_conn.commit()
    # Automatically deactivate buzzer after reset
    set_buzzer_state(False)

def add_participant(user_id, name):
    c = db_conn.cursor()
    try:
        c.execute("INSERT INTO participants (user_id, name) VALUES (?, ?)", (user_id, name))
        db_conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False

def get_participants():
    c = db_conn.cursor()
    c.execute("SELECT user_id, name FROM participants")
    return {row[0]: row[1] for row in c.fetchall()}

# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['POST'])
def login():
    name = request.form.get('name')
    user_id = request.form.get('user_id')
    
    if name and user_id:
        if add_participant(user_id, name):
            session['user_id'] = user_id
            session['user_name'] = name
            return jsonify({'success': True, 'message': f'Welcome, {name}!'})
        else:
            return jsonify({'success': False, 'message': 'This ID is already registered. Please use a different ID.'})
    
    return jsonify({'success': False, 'message': 'Please provide both name and ID.'})

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('user_name', None)
    return redirect(url_for('index'))

@app.route('/admin_login', methods=['POST'])
def admin_login():
    username = request.form.get('username')
    password = request.form.get('password')
    
    if verify_admin(username, password):
        session['admin_logged_in'] = True
        return jsonify({'success': True, 'message': 'Admin login successful!'})
    else:
        return jsonify({'success': False, 'message': 'Invalid admin credentials'})

@app.route('/admin_logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('index'))

@app.route('/press_buzzer', methods=['POST'])
def press_buzzer():
    if 'user_id' in session and get_buzzer_state():
        user_id = session['user_id']
        user_name = session['user_name']
        current_time = time.time()
        timestamp = datetime.now(pytz.timezone('UTC')).astimezone(pytz.timezone('US/Eastern')).strftime("%H:%M:%S.%f")[:-3]
        
        if add_buzzer_press(user_id, user_name, timestamp, current_time):
            return jsonify({'success': True, 'message': f'Buzzer pressed by {user_name} at {timestamp}!'})
        else:
            return jsonify({'success': False, 'message': 'You have already pressed the buzzer!'})
    elif not get_buzzer_state():
        return jsonify({'success': False, 'message': 'Buzzer is currently disabled!'})
    else:
        return jsonify({'success': False, 'message': 'Please login first!'})

@app.route('/reset_buzzer')
def reset_buzzer():
    if 'admin_logged_in' in session:
        reset_buzzer_db()
        return jsonify({'success': True, 'message': 'Buzzer reset and deactivated!'})
    else:
        return jsonify({'success': False, 'message': 'Admin access required!'})

@app.route('/toggle_buzzer', methods=['POST'])
def toggle_buzzer():
    if 'admin_logged_in' in session:
        active = request.json.get('active')
        set_buzzer_state(active)
        return jsonify({'success': True, 'message': 'Buzzer state updated!'})
    else:
        return jsonify({'success': False, 'message': 'Admin access required!'})

@app.route('/get_data')
def get_data():
    buzzer_presses = get_buzzer_presses()
    participants = get_participants()
    buzzer_state = get_buzzer_state()
    
    user_data = None
    if 'user_id' in session:
        user_id = session['user_id']
        user_press = next((press for press in buzzer_presses if press['user_id'] == user_id), None)
        user_data = {
            'user_id': user_id,
            'user_name': session.get('user_name'),
            'has_pressed': user_press is not None,
            'press_time': user_press['timestamp'] if user_press else None
        }
    
    return jsonify({
        'buzzer_presses': buzzer_presses,
        'participants': participants,
        'buzzer_state': buzzer_state,
        'user_data': user_data,
        'admin_logged_in': 'admin_logged_in' in session
    })

if __name__ == '__main__':
    app.run(debug=True)

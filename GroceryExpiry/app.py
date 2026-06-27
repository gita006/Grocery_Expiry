import os
import sqlite3
import numpy as np
from datetime import datetime
from flask import Flask, render_template, request, redirect, session

from PIL import Image
import joblib
from tensorflow.keras.models import load_model
from tensorflow.keras.applications.mobilenet_v2 import preprocess_input
from tensorflow.keras.metrics import Precision, Recall

app = Flask(__name__)
app.secret_key = "secret123"

UPLOAD_FOLDER = "static/uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# DATABASE
def init_db():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT,
        password TEXT,
        phone TEXT)''')

    c.execute('''CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        name TEXT,
        barcode TEXT,
        expiry_date TEXT)''')

    conn.commit()
    conn.close()

init_db()

# LOAD MODEL
model = load_model("model/best_model.keras",
                   custom_objects={"Precision": Precision, "Recall": Recall})

le = joblib.load("model/label_encoder.pkl")
class_names = le.classes_

def predict_image(path):
    img = Image.open(path).convert("RGB").resize((128,128))
    img = np.array(img)
    img = preprocess_input(img)
    img = np.expand_dims(img, axis=0)

    preds = model.predict(img)[0]
    idx = np.argmax(preds)

    return class_names[idx], round(preds[idx]*100,2)

# ROUTES
@app.route('/')
def home():
    return render_template('index.html')

# ================= LOGIN =================
@app.route('/login', methods=['GET','POST'])
def login():
    error = None

    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = sqlite3.connect('database.db')
        c = conn.cursor()

        c.execute("SELECT * FROM users WHERE email=? AND password=?",
                  (email, password))
        user = c.fetchone()
        conn.close()

        if user:
            session['user_id'] = user[0]
            session['email'] = user[1]

            # ✅ CHANGED HERE
            return redirect('/choice')

        else:
            error = "❌ Invalid Email or Password"

    return render_template('login.html', error=error)


# ================= CHOICE PAGE =================
@app.route('/choice')
def choice():
    if 'user_id' not in session:
        return redirect('/login')

    return render_template('choice.html', email=session.get('email'))

# ================= SIGNUP =================
@app.route('/signup', methods=['GET','POST'])
def signup():
    error = None

    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        phone = request.form['phone']

        conn = sqlite3.connect('database.db')
        c = conn.cursor()

        # ✅ check duplicate user
        c.execute("SELECT * FROM users WHERE email=?", (email,))
        if c.fetchone():
            error = "⚠️ Email already exists"
        else:
            c.execute("INSERT INTO users VALUES(NULL,?,?,?)",
                      (email, password, phone))
            conn.commit()
            conn.close()
            return redirect('/login')

        conn.close()

    return render_template('signup.html', error=error)

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect('/login')

    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT id,name,barcode,expiry_date FROM products WHERE user_id=?",
              (session['user_id'],))
    data = c.fetchall()
    conn.close()

    products = []
    fresh=expiring=expired=0
    notifications=[]

    today = datetime.today().date()

    for d in data:
        pid,name,barcode,expiry=d
        exp_date = datetime.strptime(expiry,'%Y-%m-%d').date()
        days=(exp_date-today).days

        if days>3:
            status="Fresh"; fresh+=1
        elif days>=0:
            status="Expiring Soon"; expiring+=1
            notifications.append({"name":name,"status":status})
        else:
            status="Expired"; expired+=1
            notifications.append({"name":name,"status":status})

        products.append((pid,name,barcode,expiry,status))

    return render_template('dashboard.html',
                           products=products,
                           fresh=fresh,
                           expiring=expiring,
                           expired=expired,
                           notifications=notifications)

@app.route('/scan')
def scan():
    return render_template('add_product.html')

@app.route('/add', methods=['POST'])
def add():
    name=request.form['name']
    barcode=request.form['barcode']
    expiry=request.form['expiry']

    conn=sqlite3.connect('database.db')
    c=conn.cursor()
    c.execute("INSERT INTO products VALUES(NULL,?,?,?,?)",
              (session['user_id'],name,barcode,expiry))
    conn.commit()
    conn.close()

    return redirect('/dashboard')

@app.route('/delete/<int:id>')
def delete(id):
    conn=sqlite3.connect('database.db')
    c=conn.cursor()
    c.execute("DELETE FROM products WHERE id=?",(id,))
    conn.commit()
    conn.close()

    return redirect('/dashboard')

@app.route('/fruit', methods=['GET','POST'])
def fruit():
    result=confidence=filename=None

    if request.method=='POST':
        file=request.files['file']
        if file:
            filename=file.filename
            path=os.path.join(app.config["UPLOAD_FOLDER"],filename)
            file.save(path)

            result,confidence=predict_image(path)

    return render_template('fruit.html',
                           result=result,
                           confidence=confidence,
                           filename=filename)

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')

if __name__=="__main__":
    app.run(debug=True)
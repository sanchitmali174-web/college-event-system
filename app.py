from flask import Flask, render_template, request, redirect, session, flash, send_from_directory
import sqlite3
import os
from werkzeug.utils import secure_filename
import smtplib
from email.mime.text import MIMEText
from datetime import datetime

app = Flask(__name__)
app.secret_key = "super_secret_key_change_this"

DATABASE = "database.db"
UPLOAD_FOLDER = "uploads"

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# Create uploads folder if not exists
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# ---------------- DATABASE ----------------

def init_db():
    conn = sqlite3.connect(DATABASE)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS students(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE,
        password TEXT
    )
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS events(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        description TEXT,
        date TEXT,
        time TEXT,
        venue TEXT,
        category TEXT,
        poster TEXT
    )
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS registrations(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER,
        event_id INTEGER,
        UNIQUE(student_id, event_id)
    )
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS notifications(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        subject TEXT,
        message TEXT,
        date TEXT
    )
    """)

    conn.commit()
    conn.close()

init_db()

# ---------------- HOME ----------------

@app.route("/")
def home():
    conn = sqlite3.connect(DATABASE)
    events = conn.execute("SELECT * FROM events ORDER BY id DESC").fetchall()

    applied_event_ids = []

    if "student_id" in session:
        rows = conn.execute(
            "SELECT event_id FROM registrations WHERE student_id=?",
            (session["student_id"],)
        ).fetchall()
        applied_event_ids = [r[0] for r in rows]

    conn.close()

    return render_template("home.html", events=events, applied_event_ids=applied_event_ids)

# ---------------- REGISTER ----------------

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        try:
            conn = sqlite3.connect(DATABASE)
            conn.execute(
                "INSERT INTO students(name,email,password) VALUES(?,?,?)",
                (request.form["name"], request.form["email"], request.form["password"])
            )
            conn.commit()
            conn.close()

            flash("Registration Successful! Please login.")
            return redirect("/login")

        except:
            flash("Email already exists!")

    return render_template("register.html")

# ---------------- LOGIN ----------------

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":

        conn = sqlite3.connect(DATABASE)
        user = conn.execute(
            "SELECT * FROM students WHERE email=? AND password=?",
            (request.form["email"], request.form["password"])
        ).fetchone()
        conn.close()

        if user:
            session["student_id"] = user[0]
            session["student_name"] = user[1]
            return redirect("/")
        else:
            flash("Invalid Email or Password")

    return render_template("login.html")

# ---------------- APPLY EVENT ----------------

@app.route("/apply_event", methods=["POST"])
def apply_event():
    if "student_id" not in session:
        return redirect("/login")

    conn = sqlite3.connect(DATABASE)

    try:
        conn.execute(
            "INSERT INTO registrations(student_id,event_id) VALUES(?,?)",
            (session["student_id"], request.form["event_id"])
        )
        conn.commit()
        flash("Applied successfully!")
    except:
        flash("Already applied!")

    conn.close()
    return redirect("/")

# ---------------- ADMIN LOGIN ----------------

@app.route("/admin", methods=["GET","POST"])
def admin():
    if request.method == "POST":
        if request.form["username"] == "admin" and request.form["password"] == "admin":
            session["admin"] = True
            return redirect("/admin_dashboard")
        else:
            flash("Wrong admin credentials")

    return render_template("admin_login.html")

# ---------------- ADMIN DASHBOARD ----------------

@app.route("/admin_dashboard")
def admin_dashboard():
    if "admin" not in session:
        return redirect("/admin")

    conn = sqlite3.connect(DATABASE)
    events = conn.execute("SELECT * FROM events ORDER BY id DESC").fetchall()
    conn.close()

    return render_template("admin_dashboard.html", events=events)

# ---------------- ADD EVENT ----------------

@app.route("/add_event", methods=["GET","POST"])
def add_event():
    if "admin" not in session:
        return redirect("/admin")

    if request.method == "POST":

        poster = request.files.get("poster")
        filename = ""

        if poster and poster.filename != "":
            filename = secure_filename(poster.filename)

            # prevent duplicate filename
            timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
            filename = timestamp + "_" + filename

            poster.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

        conn = sqlite3.connect(DATABASE)
        conn.execute("""
        INSERT INTO events(name,description,date,time,venue,category,poster)
        VALUES(?,?,?,?,?,?,?)
        """, (
            request.form["name"],
            request.form["description"],
            request.form["date"],
            request.form["time"],
            request.form["venue"],
            request.form["category"],
            filename
        ))
        conn.commit()
        conn.close()

        flash("Event added successfully")
        return redirect("/admin_dashboard")

    return render_template("add_event.html")

# ---------------- DELETE EVENT ----------------

@app.route("/delete_event/<int:event_id>")
def delete_event(event_id):
    if "admin" not in session:
        return redirect("/admin")

    conn = sqlite3.connect(DATABASE)
    event = conn.execute("SELECT poster FROM events WHERE id=?", (event_id,)).fetchone()

    if event and event[0]:
        poster_path = os.path.join(app.config["UPLOAD_FOLDER"], event[0])
        if os.path.exists(poster_path):
            os.remove(poster_path)

    conn.execute("DELETE FROM events WHERE id=?", (event_id,))
    conn.commit()
    conn.close()

    flash("Event deleted successfully")
    return redirect("/admin_dashboard")

# ---------------- REGISTERED STUDENTS ----------------

@app.route("/registered_students")
def registered_students():
    if "admin" not in session:
        return redirect("/admin")

    conn = sqlite3.connect(DATABASE)
    data = conn.execute("""
        SELECT students.name, students.email, events.name
        FROM registrations
        JOIN students ON students.id = registrations.student_id
        JOIN events ON events.id = registrations.event_id
    """).fetchall()
    conn.close()

    return render_template("registered_students.html", data=data)

# ---------------- ALL STUDENTS ----------------

@app.route("/students")
def all_students():
    if "admin" not in session:
        return redirect("/admin")

    conn = sqlite3.connect(DATABASE)
    students = conn.execute("SELECT * FROM students").fetchall()
    conn.close()

    return render_template("students.html", students=students)

# ---------------- NOTIFICATIONS ----------------

@app.route("/notifications", methods=["GET","POST"])
def notifications():
    if "admin" not in session:
        return redirect("/admin")

    conn = sqlite3.connect(DATABASE)

    if request.method == "POST":
        subject = request.form["subject"]
        message = request.form["message"]
        date = request.form["date"]

        conn.execute(
            "INSERT INTO notifications(subject,message,date) VALUES(?,?,?)",
            (subject, message, date)
        )
        conn.commit()

        flash("Notification saved successfully!")

    notes = conn.execute("SELECT * FROM notifications ORDER BY id DESC").fetchall()
    conn.close()

    return render_template("notifications.html", notes=notes)

# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# ---------------- SHOW POSTERS ----------------

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

# ---------------- RUN ----------------

if __name__ == "__main__":
    app.run()
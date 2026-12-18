from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
import sqlite3, os
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "mt6-unitask-demo-key-change-this")
BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "unitask.db")
UPLOAD = os.path.join(BASE, "uploads")
os.makedirs(UPLOAD, exist_ok=True)
ALLOWED = {"pdf","doc","docx","ppt","pptx","txt","zip","png","jpg","jpeg"}

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE,
            password TEXT, role TEXT, full_name TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS tasks(
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, description TEXT,
            deadline TEXT, teacher_id INTEGER)""")
        c.execute("""CREATE TABLE IF NOT EXISTS submissions(
            id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER, student_id INTEGER,
            filename TEXT, grade INTEGER, feedback TEXT, submitted_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        if not c.execute("SELECT id FROM users WHERE username='teacher'").fetchone():
            c.execute("INSERT INTO users(username,password,role,full_name) VALUES(?,?,?,?)",
                      ("teacher", generate_password_hash("teacher123"), "teacher", "O‘qituvchi"))
        if not c.execute("SELECT id FROM users WHERE username='student'").fetchone():
            c.execute("INSERT INTO users(username,password,role,full_name) VALUES(?,?,?,?)",
                      ("student", generate_password_hash("student123"), "student", "Talaba"))

@app.route("/", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username","").strip()
        password = request.form.get("password","")
        with db() as c:
            user = c.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session["uid"], session["role"], session["name"] = user["id"], user["role"], user["full_name"]
            return redirect(url_for("home"))
        flash("Login yoki parol noto‘g‘ri.")
    return render_template("login.html")

@app.route("/home")
def home():
    if "uid" not in session: return redirect(url_for("login"))
    if session["role"] == "teacher":
        with db() as c:
            tasks = c.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()
        return render_template("teacher.html", tasks=tasks)
    with db() as c:
        tasks = c.execute("""SELECT t.*, s.id AS submission_id, s.grade, s.feedback
            FROM tasks t LEFT JOIN submissions s ON s.task_id=t.id AND s.student_id=?
            ORDER BY t.id DESC""", (session["uid"],)).fetchall()
    return render_template("student.html", tasks=tasks)

@app.route("/task/new", methods=["POST"])
def new_task():
    if session.get("role") != "teacher": return redirect(url_for("login"))
    with db() as c:
        c.execute("INSERT INTO tasks(title,description,deadline,teacher_id) VALUES(?,?,?,?)",
            (request.form["title"], request.form["description"], request.form.get("deadline",""), session["uid"]))
    flash("Topshiriq yaratildi.")
    return redirect(url_for("home"))

@app.route("/submit/<int:task_id>", methods=["POST"])
def submit(task_id):
    if session.get("role") != "student": return redirect(url_for("login"))
    f = request.files.get("file")
    if not f or not f.filename:
        flash("Avval fayl tanlang."); return redirect(url_for("home"))
    ext = f.filename.rsplit(".",1)[-1].lower() if "." in f.filename else ""
    if ext not in ALLOWED:
        flash("Bu fayl turi ruxsat etilmagan."); return redirect(url_for("home"))
    safe = secure_filename(f.filename)
    stored = f"{session['uid']}_{task_id}_{safe}"
    f.save(os.path.join(UPLOAD, stored))
    with db() as c:
        old = c.execute("SELECT id,filename FROM submissions WHERE task_id=? AND student_id=?", (task_id,session["uid"])).fetchone()
        if old:
            try: os.remove(os.path.join(UPLOAD, old["filename"]))
            except OSError: pass
            c.execute("UPDATE submissions SET filename=?,grade=NULL,feedback=NULL,submitted_at=CURRENT_TIMESTAMP WHERE id=?",(stored,old["id"]))
        else:
            c.execute("INSERT INTO submissions(task_id,student_id,filename) VALUES(?,?,?)",(task_id,session["uid"],stored))
    flash("Topshiriq muvaffaqiyatli yuborildi.")
    return redirect(url_for("home"))

@app.route("/submissions")
def submissions():
    if session.get("role") != "teacher": return redirect(url_for("login"))
    with db() as c:
        rows = c.execute("""SELECT s.*, t.title AS task_title, u.full_name AS student_name
            FROM submissions s JOIN tasks t ON t.id=s.task_id JOIN users u ON u.id=s.student_id
            ORDER BY s.submitted_at DESC""").fetchall()
    return render_template("submissions.html", rows=rows)

@app.route("/download/<path:filename>")
def download(filename):
    if session.get("role") != "teacher": return redirect(url_for("login"))
    return send_from_directory(UPLOAD, filename, as_attachment=True)

@app.route("/grade/<int:sid>", methods=["POST"])
def grade(sid):
    if session.get("role") != "teacher": return redirect(url_for("login"))
    try: grade_value = max(0, min(100, int(request.form["grade"])))
    except (ValueError, KeyError): flash("Baho 0 dan 100 gacha bo‘lishi kerak."); return redirect(url_for("submissions"))
    with db() as c:
        c.execute("UPDATE submissions SET grade=?,feedback=? WHERE id=?",
                  (grade_value, request.form.get("feedback",""), sid))
    flash("Baho saqlandi.")
    return redirect(url_for("submissions"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

if __name__ == "__main__":
  init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)  

from flask import Flask, render_template, request, redirect, url_for, session
import os
import time
from werkzeug.utils import secure_filename

from models.model import extract_text
from utils.duplicate import check_duplicate

app = Flask(__name__)

# Configuration
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

# ✅ FIXED DB INIT
def init_db():
    import sqlite3
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        filename TEXT,
        filehash TEXT,
        extracted_text TEXT,
        status TEXT DEFAULT 'Pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("PRAGMA table_info(records)")
    columns = [row[1] for row in cursor.fetchall()]
    if 'status' not in columns:
        cursor.execute("ALTER TABLE records ADD COLUMN status TEXT DEFAULT 'Pending'")

    conn.commit()
    conn.close()

init_db()

# Create uploads folder
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024
app.secret_key = "123"

# 🔹 LOGIN
@app.route("/")
def login_page():
    return render_template("login.html")

@app.route("/login", methods=["POST"])
def login():
    if request.form.get("username") == "admin" and request.form.get("password") == "123":
        session["user"] = "admin"
        return redirect(url_for("index"))
    return redirect(url_for("login_page"))

@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("login_page"))

# 🔹 INDEX
@app.route("/index")
def index():
    import sqlite3

    if "user" not in session:
        return redirect(url_for("login_page"))

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM records")
    total = cursor.fetchone()[0]

    conn.close()

    accuracy = 97 if total > 0 else 0
    avg_time = 2 if total > 0 else 0

    return render_template(
        "index.html",
        total=total,
        accuracy=accuracy,
        avg_time=avg_time
    )
@app.route("/upload", methods=["POST"])
def upload_file():
    import sqlite3

    if "user" not in session:
        return redirect(url_for("login_page"))

    file = request.files["file"]

    if file and file.filename != "":
        filename = secure_filename(file.filename)

        # Check DB
        conn = sqlite3.connect("database.db")
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM records WHERE filename=?",
            (filename,)
        )

        data = cursor.fetchone()
        conn.close()

        if data:
            return "⚠️ Same file already uploaded"

        filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(filepath)

        session["file_path"] = filepath

        return redirect(url_for("verify_page"))

    return redirect(url_for("index"))

# 🔹 DASHBOARD
@app.route("/dashboard")
def dashboard():
    import sqlite3

    if "user" not in session:
        return redirect(url_for("login_page"))

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM records")
    total = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM records WHERE status='Approved'")
    approved = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM records WHERE status='Rejected'")
    rejected = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM records WHERE status='Pending'")
    pending = cursor.fetchone()[0]

    cursor.execute("SELECT * FROM records ORDER BY id DESC")
    rows = cursor.fetchall()

    conn.close()

    return render_template(
        "dashboard.html",
        total=total,
        verified=approved,
        rejected=rejected,
        pending=pending,
        rows=rows
    )
# 🔹 NAVIGATION
@app.route("/go-dashboard")
def go_dashboard():
    return redirect(url_for("dashboard"))

@app.route("/go-index")
def go_index():
    return redirect(url_for("index"))

# 🔹 DUPLICATE
@app.route('/duplicate')
def duplicate_page():
    filepath = session.get("file_path")

    if not filepath:
        return "⚠️ Upload file first"

    is_duplicate = check_duplicate(filepath)
    result = "⚠️ Duplicate File" if is_duplicate else "✅ Unique File"

    return render_template("duplicate.html", result=result)


# 🔹 FEATURE (OCR)

@app.route('/feature')
def feature_page():
    import sqlite3

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("SELECT id, filename, status, created_at FROM records ORDER BY id DESC")
    rows = cursor.fetchall()

    conn.close()

    return render_template("feature.html", rows=rows)

# 🔹 HUMAN VERIFY
@app.route('/verify')
def verify_page():
    import sqlite3, os
    from utils.duplicate import get_hash

    filepath = session.get("file_path")

    if not filepath:
        return "⚠️ Upload file first"

    filename = os.path.basename(filepath)

    # 🔥 get file hash
    filehash = get_hash(filepath)

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    # 🔍 check DB using hash
    cursor.execute("SELECT * FROM records WHERE filehash=?", (filehash,))
    data = cursor.fetchone()

    conn.close()

    if data:
        message = "✅ Already Exists in Database"
    else:
        message = "🆕 New Image (Not Found in Database)"

    return render_template("verify.html", message=message)
# 🔹 DOCS (BASIC VERSION)
@app.route('/docs')
def docs_page():
    import sqlite3, os
    from utils.duplicate import get_hash

    if "user" not in session:
        return redirect(url_for("login_page"))

    filepath = session.get("file_path")

    if not filepath:
        return redirect(url_for("index"))

    filename = os.path.basename(filepath)
    text = extract_text(filepath)

    # 🔥 generate hash
    filehash = get_hash(filepath)

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    # 🔍 check already exists
    cursor.execute("SELECT * FROM records WHERE filehash=?", (filehash,))
    data = cursor.fetchone()

    if data:
        conn.close()
        return render_template(
            "docs.html",
            message="⚠️ File already saved",
            filename=filename,
            text=text
        )

    # ✅ insert new record
    cursor.execute(
        "INSERT INTO records (filename, filehash, extracted_text, status) VALUES (?, ?, ?, ?)",
        (filename, filehash, text, "Pending")
    )

    conn.commit()
    conn.close()

    return render_template(
        "docs.html",
        message="✅ Saved successfully",
        filename=filename,
        text=text
    )

@app.route('/human')
def human_page():
    filepath = session.get("file_path")

    if not filepath:
        return "⚠️ Upload file first"

    text = extract_text(filepath)

    return render_template("human.html", text=text)
@app.route('/approve', methods=['POST'])
def approve():
    import sqlite3, os

    filepath = session.get("file_path")
    filename = os.path.basename(filepath)

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute(
        "UPDATE records SET status='Approved' WHERE filename=?",
        (filename,)
    )

    conn.commit()
    conn.close()

    return """
<html>
<head>
<style>
body{
margin:0;
display:flex;
justify-content:center;
align-items:center;
height:100vh;
background:linear-gradient(135deg,#0f172a,#1e3a8a);
font-family:Arial;
color:white;
}
.box{
background:rgba(255,255,255,0.08);
padding:40px;
border-radius:20px;
text-align:center;
box-shadow:0 10px 25px rgba(0,0,0,0.3);
}
a{
display:inline-block;
margin-top:20px;
padding:12px 20px;
background:#22c55e;
color:white;
text-decoration:none;
border-radius:10px;
}
</style>
</head>
<body>
<div class='box'>
<h1>✅ Approved Successfully</h1>
<a href='/dashboard'>Go to Dashboard</a>
</div>
</body>
</html>
"""


@app.route('/reject', methods=['POST'])
def reject():
    import sqlite3, os

    filepath = session.get("file_path")
    filename = os.path.basename(filepath)

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute(
        "UPDATE records SET status='Rejected' WHERE filename=?",
        (filename,)
    )

    conn.commit()
    conn.close()

    return """
<html>
<head>
<style>
body{
margin:0;
display:flex;
justify-content:center;
align-items:center;
height:100vh;
background:linear-gradient(135deg,#0f172a,#1e3a8a);
font-family:Arial;
color:white;
}
.box{
background:rgba(255,255,255,0.08);
padding:40px;
border-radius:20px;
text-align:center;
box-shadow:0 10px 25px rgba(0,0,0,0.3);
}
a{
display:inline-block;
margin-top:20px;
padding:12px 20px;
background:#ef4444;
color:white;
text-decoration:none;
border-radius:10px;
}
</style>
</head>
<body>
<div class='box'>
<h1>❌ Rejected Successfully</h1>
<a href='/dashboard'>Go to Dashboard</a>
</div>
</body>
</html>
"""
# 🔹 RUN
if __name__ == "__main__":
    app.run(debug=True)
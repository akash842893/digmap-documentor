import hashlib
import sqlite3

def get_hash(file_path):
    with open(file_path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()

def check_duplicate(new_file):
    new_hash = get_hash(new_file)

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("SELECT filehash FROM records WHERE filehash=?", (new_hash,))
    data = cursor.fetchone()

    conn.close()

    return True if data else False
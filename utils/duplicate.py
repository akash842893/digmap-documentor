import hashlib
import os
import sqlite3
from pathlib import Path


def get_hash(file_path):
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    with open(file_path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def check_duplicate(new_file):
    try:
        new_hash = get_hash(new_file)
    except FileNotFoundError:
        return False

    db_path = str(Path(__file__).resolve().parent.parent / "database.db")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM records WHERE filehash = ?", (new_hash,))
    data = cursor.fetchone()
    conn.close()
    return data is not None
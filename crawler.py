import os
import json
import sqlite3
from datetime import datetime
import requests
from bs4 import BeautifulSoup

DB_PATH = "recruitment.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    with open("schema.sql", "r", encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    conn.close()

def fetch_and_archive(source_type, notice_id, url):
    init_db()
    try:
        resp = requests.get(url, timeout=10)
        resp.encoding = resp.apparent_encoding
        html_content = resp.text
    except Exception as e:
        print(f"Fetch failed for {url}: {e}")
        return None

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    raw_dir = f"./data/raw/{notice_id}"
    os.makedirs(raw_dir, exist_ok=True)

    html_path = f"{raw_dir}/{timestamp}.html"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    soup = BeautifulSoup(html_content, 'html.parser')
    title = soup.select_one("h2, .title, title")
    title_text = title.get_text(strip=True) if title else "제목 미확인"

    parsed_data = {
        "notice_id": notice_id,
        "source_type": source_type,
        "institution": "기관명 추출 필요",
        "title": title_text,
        "original_url": url,
        "fetched_at": timestamp
    }

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        OR INSERT INTO notices (notice_id, source_type, institution, title, original_url)
        VALUES (?, ?, ?, ?, ?)
    """, (notice_id, source_type, parsed_data["institution"], title_text, url)) if hasattr(cursor, "execute") else None # standard sqlite upsert or insert/ignore

    cursor.execute("""
        INSERT OR IGNORE INTO notices (notice_id, source_type, institution, title, original_url)
        VALUES (?, ?, ?, ?, ?)
    """, (notice_id, source_type, parsed_data["institution"], title_text, url))

    cursor.execute("""
        INSERT INTO raw_archives (notice_id, fetched_at, raw_html, parsed_json)
        VALUES (?, ?, ?, ?)
    """, (notice_id, timestamp, html_content, json.dumps(parsed_data, ensure_ascii=False)))

    conn.commit()
    conn.close()
    return parsed_data

if __name__ == "__main__":
    init_db()
    print("Database initialized and crawler skeleton ready.")

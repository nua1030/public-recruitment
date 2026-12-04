import sqlite3
import json
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from typing import List, Optional
from rule_engine import BonusRuleEngine

app = FastAPI(title="대한민국 공공기관 채용정보 및 가산점 포털")

DB_PATH = "recruitment.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    with open("schema.sql", "r", encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    conn.close()

def get_db():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_sample_data():
    init_db()
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM notices")
    if cursor.fetchone()[0] == 0:
        sample_notices = [
            ("JOB-001", "JOBALIO", "한국고용정보원", "2026년도 한국고용정보원 2차 직원 채용 공고", "정규직·무기계약직", "인천·충북", "2026-09-07", "2026-09-22", "https://job.alio.go.kr/recruitview.do?idx=304653"),
            ("JOB-002", "DIRECT", "한국전력기술", "채용공고 원문 확인", None, None, None, None, "https://kepco-enc.com/board.es?act=view&bid=0002&list_no=45062&mid=a10106020000"),
            ("JOB-003", "DIRECT", "대전교통공사", "정정공고 원문 확인", None, None, None, None, "https://djtc.kr/kor/board.do?bbsIdx=21937&menuIdx=366")
        ]
        cursor.executemany("""
            INSERT OR IGNORE INTO notices (notice_id, source_type, institution, title, employment_type, region, posted_date, deadline, original_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, sample_notices)
        
        cursor.execute("""
            INSERT INTO revisions (notice_id, revision_date, target_field, old_value, new_value, verified)
            VALUES ('JOB-003', '2026-10-12', '필기시험과목', '경영학개론', '회계학개론', 1)
        """)
        conn.commit()
    # Repair only the original demo seed rows; leave other contributors' records untouched.
    cursor.execute("""UPDATE notices SET title=?, employment_type=?, region=?, posted_date=?, deadline=?, original_url=?
        WHERE notice_id='JOB-001' AND source_type='JOBALIO' AND title='2026년 하반기 직원 채용 (정보화 일반)'""",
        ("2026년도 한국고용정보원 2차 직원 채용 공고", "정규직·무기계약직", "인천·충북", "2026-09-07", "2026-09-22", "https://job.alio.go.kr/recruitview.do?idx=304653"))
    cursor.execute("""UPDATE notices SET title=?, employment_type=NULL, region=NULL, posted_date=NULL, deadline=NULL, original_url=?
        WHERE notice_id='JOB-002' AND source_type='DIRECT' AND title='신입사원 채용 서류전형 가산점 공고'""",
        ("채용공고 원문 확인", "https://kepco-enc.com/board.es?act=view&bid=0002&list_no=45062&mid=a10106020000"))
    cursor.execute("""UPDATE notices SET title=?, employment_type=NULL, region=NULL, posted_date=NULL, deadline=NULL, original_url=?
        WHERE notice_id='JOB-003' AND source_type='DIRECT' AND title='직원 채용 정정공고 (경영학개론->회계학개론)'""",
        ("정정공고 원문 확인", "https://djtc.kr/kor/board.do?bbsIdx=21937&menuIdx=366"))
    # Existing seeded revision was illustrative, not source-verified; keep it out of public results.
    cursor.execute("UPDATE revisions SET verified = 0 WHERE notice_id = 'JOB-003' AND verified = 1")
    conn.commit()
    conn.close()

init_sample_data()

@app.get("/api/jobs")
def api_get_jobs(keyword: Optional[str] = None, region: Optional[str] = None):
    conn = get_db()
    query = "SELECT * FROM notices WHERE 1=1"
    params = []
    if keyword:
        query += " AND (title LIKE ? OR institution LIKE ?)"
        params.extend([f"%{keyword}%", f"%{keyword}%"])
    if region:
        query += " AND region = ?"
        params.append(region)
    cursor = conn.cursor()
    rows = cursor.execute(query, params).fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.get("/api/revisions")
def api_get_revisions():
    conn = get_db()
    cursor = conn.cursor()
    rows = cursor.execute("SELECT r.*, n.institution, n.title FROM revisions r JOIN notices n ON r.notice_id = n.notice_id").fetchall()
    conn.close()
    return [dict(row) for row in rows]

class CalcRequest(BaseModel):
    group_name: str
    calculation_type: str
    max_score: float
    max_count: int
    items: List[dict]

@app.post("/api/calculator/evaluate")
def api_evaluate(req: CalcRequest):
    config = {
        "group_name": req.group_name,
        "calculation_type": req.calculation_type,
        "max_score": req.max_score,
        "max_count": req.max_count
    }
    result = BonusRuleEngine.evaluate(config, req.items)
    return result

@app.get("/", response_class=HTMLResponse)
def index():
    with open("templates/index.html", "r", encoding="utf-8") as page:
        return page.read()



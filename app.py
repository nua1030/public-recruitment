import sqlite3
import json
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from typing import List, Optional
from rule_engine import BonusRuleEngine

app = FastAPI(title="대한민국 공공기관 채용정보 및 가산점 포털")

import archive
from fastapi import HTTPException

DB_PATH = "recruitment.db"


def jobs_from_archive(keyword=None):
    with archive.connect(DB_PATH) as db:
        rows = db.execute("""
            SELECT n.notice_id, n.source_type, n.institution, n.title, n.employment_type, n.region,
                   n.posted_date, n.deadline, n.original_url, v.id AS version_id, v.collected_at
            FROM current_versions v JOIN notices n ON n.notice_id = v.notice_id
            ORDER BY COALESCE(n.posted_date, '') DESC, n.notice_id DESC
        """).fetchall()
    result = [dict(row) for row in rows]
    if keyword:
        needle = keyword.lower()
        result = [row for row in result if needle in f"{row['institution']} {row['title']}".lower()]
    return result


@app.get("/api/jobs")
def api_get_jobs(keyword: Optional[str] = None, region: Optional[str] = None):
    rows = jobs_from_archive(keyword)
    if region:
        rows = [row for row in rows if row["region"] == region]
    return rows


@app.get("/api/revisions")
def api_get_revisions():
    # Revisions are published only after manual verification; none are verified from the crawler yet.
    return []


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


@app.get("/api/status")
def api_status():
    with archive.connect(DB_PATH) as db:
        counts = db.execute("SELECT COUNT(*) FROM current_versions").fetchone()[0]
        last = db.execute("SELECT MAX(collected_at) FROM notice_versions").fetchone()[0]
        failures = db.execute("SELECT COUNT(*) FROM crawl_events").fetchone()[0]
    return {"collected_notices": counts, "last_collected_at": last, "crawl_failures": failures}



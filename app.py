import hashlib
import hmac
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


def public_rules(notice_id):
    """Reviewed rule groups only. Anything unreviewed is reported as unreviewed, never as zero."""
    with archive.connect(DB_PATH) as db:
        status = archive.review_status(db, notice_id)
        review = archive.get_review(db, notice_id) if status == "reviewed" else None
    if status == "stale":
        # Source changed after review: show nothing that could be scored until someone re-reviews.
        return {"status": "stale", "groups": [], "conditions": []}
    if not review:
        return {"status": "unreviewed", "groups": [], "conditions": []}
    return {"status": "reviewed", "reviewed_at": review["reviewed_at"], "groups": review["rule_groups"],
            "conditions": review["conditions"]}


def calculate_public(notice_id, payload):
    rules = public_rules(notice_id)
    if rules["status"] != "reviewed":
        raise ValueError("검수된 계산 규칙이 없어 계산할 수 없습니다.")
    selected = set(payload.get("selected", []))
    allowed = {item["name"]: (group, item) for group in rules["groups"] for item in group["items"]}
    unknown = selected - set(allowed)
    if unknown:
        raise ValueError("검수된 항목이 아닙니다: " + ", ".join(sorted(unknown)))
    items = []
    for name in selected:
        group, item = allowed[name]
        items.append({"name": name, "score": item["score"], "exam": group["group"]})
    groups = [g for g in rules["groups"]]
    # Apply each reviewed group with its own calculation type.
    total, applied, excluded = 0, [], []
    for group in groups:
        group_items = [i for i in items if i["exam"] == group["group"]]
        if not group_items:
            continue
        result = BonusRuleEngine.evaluate({"group_name": group["group"], "calculation_type": group["calculation_type"],
                                           "max_score": group.get("max_score", 1000), "max_count": group.get("max_count", len(group_items))},
                                          group_items)
        total += result["total_score"]
        applied += result["applied"]
        excluded += result["excluded"]
    return {"status": "reviewed", "total_score": total, "applied": applied, "excluded": excluded,
            "reviewed_at": rules["reviewed_at"]}


import os
from fastapi import Header


REVIEWERS_FILE = os.environ.get("REVIEWERS_FILE", "/etc/public-recruitment/reviewers.json")


def _load_reviewers():
    """reviewers.json: {"<reviewer_id>": "<sha256 hex of token>"}. Plaintext tokens are never stored."""
    try:
        with open(REVIEWERS_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def require_reviewer(token):
    """Return the reviewer id for a valid token, else 403. Ids come from the server file, not the form."""
    if not token:
        raise HTTPException(status_code=403, detail="검수자 인증이 필요합니다.")
    digest = hashlib.sha256(token.encode()).hexdigest()
    for reviewer_id, expected in _load_reviewers().items():
        if hmac.compare_digest(digest, str(expected)):
            return reviewer_id
    raise HTTPException(status_code=403, detail="검수자 인증이 필요합니다.")


@app.get("/api/review/notices")
def api_review_notices(x_review_token: Optional[str] = Header(default=None)):
    require_reviewer(x_review_token)
    with archive.connect(DB_PATH) as db:
        rows = db.execute("""SELECT n.notice_id, n.institution, n.title, n.original_url, v.id AS version_id,
            v.collected_at, (SELECT COUNT(*) FROM source_documents d WHERE d.version_id=v.id) AS documents,
            (SELECT COUNT(*) FROM notice_reviews r WHERE r.version_id=v.id) AS reviews
            FROM current_versions v JOIN notices n ON n.notice_id=v.notice_id ORDER BY n.notice_id DESC""").fetchall()
        result = []
        for r in rows:
            item = dict(r)
            item["review_status"] = archive.review_status(db, item["notice_id"])
            item["changed_documents"] = archive.changed_documents(db, item["notice_id"]) if item["review_status"] == "stale" else []
            result.append(item)
    return result


@app.get("/api/review/notices/{notice_id}/documents")
def api_review_documents(notice_id: str, x_review_token: Optional[str] = Header(default=None)):
    require_reviewer(x_review_token)
    with archive.connect(DB_PATH) as db:
        version = db.execute("SELECT id FROM current_versions WHERE notice_id=?", (notice_id,)).fetchone()
        if not version:
            raise HTTPException(status_code=404, detail="공고가 없습니다.")
        docs = db.execute("""SELECT id, name, media_type, length(content) AS bytes, extracted_text
            FROM source_documents WHERE version_id=? ORDER BY id""", (version["id"],)).fetchall()
    return {"version_id": version["id"], "documents": [{**dict(d), "extracted_text": d["extracted_text"][:20000]} for d in docs]}


@app.post("/api/review/notices/{notice_id}")
def api_review_save(notice_id: str, payload: dict, x_review_token: Optional[str] = Header(default=None)):
    reviewer_id = require_reviewer(x_review_token)
    try:
        with archive.connect(DB_PATH) as db:
            version = db.execute("SELECT id FROM current_versions WHERE notice_id=?", (notice_id,)).fetchone()
            if not version or version["id"] != payload.get("version_id"):
                raise ValueError("공고 원문이 바뀌었습니다. 다시 불러온 뒤 검수하세요.")
            review_id = archive.publish_review(db, notice_id, version["id"], reviewer_id,
                                               bool(payload.get("history_checked")), payload.get("conditions", []),
                                               payload.get("rule_groups", []))
    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=422, detail=str(error))
    return {"review_id": review_id}


@app.get("/review", response_class=HTMLResponse)
def review_page():
    with open("templates/review.html", "r", encoding="utf-8") as page:
        return page.read()


@app.get("/api/notices/{notice_id}/rules")
def api_notice_rules(notice_id: str):
    return public_rules(notice_id)


@app.post("/api/notices/{notice_id}/calculate")
def api_notice_calculate(notice_id: str, payload: dict):
    try:
        return calculate_public(notice_id, payload)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))


@app.get("/api/revisions")
def api_get_revisions():
    """Only manually verified corrections (revisions.verified=1) are public."""
    with archive.connect(DB_PATH) as db:
        rows = db.execute("""SELECT revision_id, notice_id, revision_date, target_field, old_value, new_value,
            attachment_diff_url FROM revisions WHERE verified=1 ORDER BY revision_date DESC, revision_id DESC""").fetchall()
    return [dict(r) for r in rows]


@app.get("/", response_class=HTMLResponse)
def index():
    with open("templates/public.html", "r", encoding="utf-8") as page:
        return page.read()


@app.get("/api/history")
def api_history(term: Optional[str] = None):
    """Counts only reviewed notices. Each row is one notice, so repeated mentions inside one notice are not inflated."""
    with archive.connect(DB_PATH) as db:
        reviewed = db.execute("""SELECT v.notice_id, r.conditions FROM current_reviews r
            JOIN current_versions v ON v.id = r.version_id""").fetchall()
    sample = len(reviewed)
    counts = {}
    for row in reviewed:
        for cond in json.loads(row["conditions"]):
            if term and term not in cond.get("term", ""):
                continue
            kind = cond.get("kind", "mention")
            counts.setdefault(kind, set()).add(row["notice_id"])
    return {"reviewed_notices": sample, "term": term,
            "by_kind": {kind: len(ids) for kind, ids in counts.items()}}


@app.get("/api/status")
def api_status():
    with archive.connect(DB_PATH) as db:
        counts = db.execute("SELECT COUNT(*) FROM current_versions").fetchone()[0]
        last = db.execute("SELECT MAX(collected_at) FROM notice_versions").fetchone()[0]
        failures = db.execute("SELECT COUNT(*) FROM crawl_events").fetchone()[0]
    return {"collected_notices": counts, "last_collected_at": last, "crawl_failures": failures}


@app.get("/api/notices/{notice_id}/detail")
def api_notice_detail(notice_id: str):
    with archive.connect(DB_PATH) as db:
        notice = db.execute("SELECT * FROM notices WHERE notice_id=?", (notice_id,)).fetchone()
        if not notice:
            raise HTTPException(status_code=404, detail="공고를 찾을 수 없습니다.")
        version = db.execute("SELECT id, collected_at FROM current_versions WHERE notice_id=?", (notice_id,)).fetchone()
        docs = []
        if version:
            docs = db.execute("SELECT id, name, media_type, extracted_text FROM source_documents WHERE version_id=?", (version["id"],)).fetchall()
        rules = public_rules(notice_id)
    return {
        "notice": dict(notice),
        "rules": rules,
        "documents": [dict(d) for d in docs]
    }

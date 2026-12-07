import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIELDS = ('notice_id', 'source_type', 'institution', 'title', 'employment_type', 'region',
          'posted_date', 'deadline', 'original_url')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


@contextmanager
def connect(path=None):
    db = sqlite3.connect(path or os.environ.get('RECRUITMENT_DB') or ROOT / 'recruitment.db', timeout=15)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    try:
        for file in ('schema.sql', 'archive.sql'):
            db.executescript((ROOT / file).read_text(encoding='utf-8'))
        with db:
            yield db
    finally:
        db.close()


def crawl_error(db, url, error, notice_id=None):
    db.execute('INSERT INTO crawl_events(notice_id,url,checked_at,error) VALUES(?,?,?,?)',
               (notice_id, url, now(), str(error)[:2000]))


def save_notice(db, notice, documents):
    """Publish current metadata only with a complete downloaded snapshot."""
    notice_id = notice['notice_id']
    latest = db.execute('SELECT id,fingerprint FROM current_versions WHERE notice_id=?', (notice_id,)).fetchone()
    failed = [doc for doc in documents if doc['content'] is None]
    for doc in failed:
        crawl_error(db, doc['url'], doc['error'] or '다운로드 실패', notice_id)
    if not documents or documents[0]['content'] is None or (failed and latest):
        return latest['id'] if latest else None
    payload = []
    for doc in documents:
        if doc['content'] is not None:
            payload.append((doc, hashlib.sha256(doc['content']).hexdigest()))
    metadata = [notice.get(key) for key in FIELDS]
    # HTML chrome can change independently of the notice. Keep raw HTML, version against its extracted body.
    signature = [(d['url'], hashlib.sha256(d['text'] if isinstance(d['text'], bytes) else str(d['text']).encode('utf-8')).hexdigest() if i == 0 and d['text'] else sha)
                 for i, (d, sha) in enumerate(payload)]
    fingerprint = hashlib.sha256(json.dumps([metadata, signature, [d['url'] for d in failed]],
                                           ensure_ascii=False).encode()).hexdigest()
    if latest and latest['fingerprint'] == fingerprint:
        return latest['id']
    db.execute('''INSERT INTO notices(notice_id,source_type,institution,title,employment_type,region,posted_date,deadline,original_url)
        VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(notice_id) DO UPDATE SET title=excluded.title,
        employment_type=excluded.employment_type, region=excluded.region, posted_date=excluded.posted_date,
        deadline=excluded.deadline, original_url=excluded.original_url''', metadata)
    version = db.execute('INSERT INTO notice_versions(notice_id,fingerprint,collected_at) VALUES(?,?,?)',
                         (notice_id, fingerprint, now())).lastrowid
    db.executemany('''INSERT INTO source_documents(version_id,url,name,media_type,digest,content,extracted_text)
        VALUES(?,?,?,?,?,?,?)''', [(version, d['url'], d['name'], d['media_type'], sha, d['content'], d['text'] or '')
                                  for d, sha in payload])
    return version


KINDS = {'eligibility': '응시자격', 'score': '가산점', 'preference': '기타 우대',
         'exam': '시험과목', 'excluded': '불인정', 'mention': '단순 언급'}
CALC_TYPES = {'HIGHEST', 'MAX_CAP', 'SUM', 'SAME_EXAM_HIGHEST'}


def get_review(db, notice_id):
    row = db.execute('SELECT * FROM current_reviews WHERE notice_id=?', (notice_id,)).fetchone()
    if not row:
        return None
    return {**dict(row), 'conditions': json.loads(row['conditions']), 'rule_groups': json.loads(row['rule_groups'])}


def publish_review(db, notice_id, version, reviewer, history_checked, conditions, rule_groups):
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    current = db.execute('SELECT id FROM current_versions WHERE notice_id=?', (notice_id,)).fetchone()
    if not current or current['id'] != version:
        raise ValueError('공고 원문 버전이 바뀌었습니다. 새로고침 후 다시 검수하세요.')
    documents = {d['id']: d for d in db.execute('SELECT * FROM source_documents WHERE version_id=?', (version,))}

    def check_evidence(record):
        doc = documents.get(record['document_id'])
        text = ' '.join(record['quote'].split())
        if not doc or not text or text not in ' '.join(doc['extracted_text'].split()):
            raise ValueError('인용 문구가 선택한 문서에서 확인되지 않습니다. 원문 추출문을 확인하세요.')
        return {**record, 'quote': text, 'url': doc['url'], 'document_name': doc['name']}

    conditions = [check_evidence(c) for c in conditions]
    rule_groups = [check_evidence(g) for g in rule_groups]
    for group in rule_groups:
        if not group.get('group') or group.get('calculation_type') not in CALC_TYPES:
            raise ValueError('가산점 그룹에는 group과 calculation_type(HIGHEST/MAX_CAP/SUM)이 필요합니다.')
        for item in group.get('items', []):
            if not item.get('name') or not isinstance(item.get('score'), (int, float)):
                raise ValueError('가산점 항목에는 name과 숫자 score가 필요합니다.')
    final_reviewer = f"agent-assisted ({reviewer})" if reviewer not in ("hermes-review",) and not reviewer.startswith("agent") else reviewer
    return db.execute('''INSERT INTO notice_reviews(version_id,reviewed_at,reviewer,history_checked,conditions,rule_groups)
        VALUES(?,?,?,?,?,?)''', (version, now(), final_reviewer, history_checked, json.dumps(conditions, ensure_ascii=False),
                                 json.dumps(rule_groups, ensure_ascii=False))).lastrowid


def review_status(db, notice_id):
    """'reviewed': current version has a review. 'stale': an older version was reviewed and the source
    changed since. 'unreviewed': never reviewed. Stale reviews never feed points."""
    current = db.execute('SELECT id FROM current_versions WHERE notice_id=?', (notice_id,)).fetchone()
    if not current:
        return 'unreviewed'
    if db.execute('SELECT 1 FROM notice_reviews WHERE version_id=?', (current['id'],)).fetchone():
        return 'reviewed'
    older = db.execute('''SELECT 1 FROM notice_reviews r JOIN notice_versions v ON v.id = r.version_id
        WHERE v.notice_id = ?''', (notice_id,)).fetchone()
    return 'stale' if older else 'unreviewed'


def changed_documents(db, notice_id):
    """Attachments that differ between the last reviewed version and the current one.
    Keyed by url: unchanged = same digest, changed = digest differs, added/removed = only on one side."""
    reviewed = db.execute('''SELECT r.version_id FROM notice_reviews r JOIN notice_versions v ON v.id = r.version_id
        WHERE v.notice_id = ? ORDER BY r.id DESC LIMIT 1''', (notice_id,)).fetchone()
    current = db.execute('SELECT id FROM current_versions WHERE notice_id = ?', (notice_id,)).fetchone()
    if not reviewed or not current or reviewed['version_id'] == current['id']:
        return []
    old = {r['url']: (r['name'], r['digest']) for r in db.execute(
        'SELECT url, name, digest FROM source_documents WHERE version_id = ?', (reviewed['version_id'],))}
    new = {r['url']: (r['name'], r['digest']) for r in db.execute(
        'SELECT url, name, digest FROM source_documents WHERE version_id = ?', (current['id'],))}
    changes = []
    for url in sorted(set(old) | set(new)):
        if url not in old:
            changes.append({'name': new[url][0], 'change': 'added'})
        elif url not in new:
            changes.append({'name': old[url][0], 'change': 'removed'})
        elif old[url][1] != new[url][1]:
            changes.append({'name': new[url][0], 'change': 'changed'})
    return changes

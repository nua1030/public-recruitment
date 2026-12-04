-- 공공기관 채용공고·가산점 서비스 스키마 (SQLite 기반 로컬 프로토타입)

CREATE TABLE IF NOT EXISTS notices (
    notice_id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,
    institution TEXT NOT NULL,
    title TEXT NOT NULL,
    employment_type TEXT,
    region TEXT,
    posted_date TEXT,
    deadline TEXT,
    original_url TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS raw_archives (
    archive_id INTEGER PRIMARY KEY AUTOINCREMENT,
    notice_id TEXT,
    fetched_at TEXT,
    raw_html TEXT,
    parsed_json TEXT,
    FOREIGN KEY (notice_id) REFERENCES notices(notice_id)
);

CREATE TABLE IF NOT EXISTS bonus_rules (
    rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
    notice_id TEXT,
    group_name TEXT NOT NULL,
    calculation_type TEXT NOT NULL, -- 'HIGHEST', 'SUM', 'MAX_CAP'
    max_score REAL,
    max_count INTEGER,
    FOREIGN KEY (notice_id) REFERENCES notices(notice_id)
);

CREATE TABLE IF NOT EXISTS revisions (
    revision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    notice_id TEXT,
    revision_date TEXT,
    target_field TEXT,
    old_value TEXT,
    new_value TEXT,
    attachment_diff_url TEXT,
    verified BOOLEAN DEFAULT 0,
    FOREIGN KEY (notice_id) REFERENCES notices(notice_id)
);

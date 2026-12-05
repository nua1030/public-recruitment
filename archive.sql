CREATE TABLE IF NOT EXISTS notice_versions (
    id INTEGER PRIMARY KEY,
    notice_id TEXT NOT NULL REFERENCES notices(notice_id),
    fingerprint TEXT NOT NULL,
    collected_at TEXT NOT NULL,
    UNIQUE(notice_id, fingerprint, id)
);
CREATE INDEX IF NOT EXISTS version_by_notice ON notice_versions(notice_id, id DESC);

CREATE TABLE IF NOT EXISTS source_documents (
    id INTEGER PRIMARY KEY,
    version_id INTEGER NOT NULL REFERENCES notice_versions(id),
    url TEXT NOT NULL,
    name TEXT NOT NULL,
    media_type TEXT NOT NULL,
    digest TEXT NOT NULL,
    content BLOB NOT NULL,
    extracted_text TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS crawl_events (
    id INTEGER PRIMARY KEY,
    notice_id TEXT,
    url TEXT NOT NULL,
    checked_at TEXT NOT NULL,
    error TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notice_reviews (
    id INTEGER PRIMARY KEY,
    version_id INTEGER NOT NULL REFERENCES notice_versions(id),
    reviewed_at TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    history_checked INTEGER NOT NULL CHECK (history_checked IN (0,1)),
    conditions TEXT NOT NULL,
    rule_groups TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS review_by_version ON notice_reviews(version_id, id DESC);

CREATE VIEW IF NOT EXISTS current_versions AS
    SELECT v.* FROM notice_versions v WHERE v.id = (
        SELECT MAX(id) FROM notice_versions WHERE notice_id = v.notice_id
    );
CREATE VIEW IF NOT EXISTS current_reviews AS
    SELECT r.*, v.notice_id FROM notice_reviews r JOIN current_versions v ON v.id = r.version_id
    WHERE r.id = (SELECT MAX(id) FROM notice_reviews WHERE version_id = v.id);

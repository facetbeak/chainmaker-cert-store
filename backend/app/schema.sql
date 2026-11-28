CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE CHECK (length(username) BETWEEN 1 AND 64),
    password_hash BLOB NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('query', 'uni', 'edu')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS mock_certificates (
    cert_id TEXT PRIMARY KEY,
    student_id TEXT NOT NULL,
    name TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS mock_student_lookup ON mock_certificates(student_id, name);

CREATE TABLE IF NOT EXISTS mock_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cert_id TEXT NOT NULL REFERENCES mock_certificates(cert_id),
    operation TEXT NOT NULL,
    operator TEXT NOT NULL,
    tx_id TEXT NOT NULL UNIQUE,
    occurred_at TEXT NOT NULL
);


CREATE TABLE IF NOT EXISTS investigations (
    investigation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    platforms TEXT NOT NULL,
    status TEXT DEFAULT 'created',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS accounts (
    account_id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    external_account_id TEXT NOT NULL,
    username TEXT,
    display_name TEXT,
    account_created_at TEXT,
    profile_image_url TEXT,
    followers INTEGER DEFAULT 0,
    source_type TEXT NOT NULL,
    metadata_json TEXT,
    UNIQUE(platform, external_account_id)
);

CREATE TABLE IF NOT EXISTS posts (
    post_id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL,
    platform TEXT NOT NULL,
    external_post_id TEXT,
    account_id INTEGER,
    username TEXT,
    text TEXT NOT NULL,
    published_at TEXT NOT NULL,
    url TEXT,
    likes INTEGER DEFAULT 0,
    shares INTEGER DEFAULT 0,
    views INTEGER DEFAULT 0,
    comments INTEGER DEFAULT 0,
    media_type TEXT,
    media_urls_json TEXT,
    language TEXT,
    source_type TEXT NOT NULL,
    collected_at TEXT DEFAULT CURRENT_TIMESTAMP,
    raw_metadata_json TEXT,

    FOREIGN KEY (investigation_id)
        REFERENCES investigations(investigation_id),

    FOREIGN KEY (account_id)
        REFERENCES accounts(account_id)
);

CREATE INDEX IF NOT EXISTS idx_posts_investigation
ON posts(investigation_id);

CREATE INDEX IF NOT EXISTS idx_posts_platform
ON posts(platform);

CREATE INDEX IF NOT EXISTS idx_posts_published_at
ON posts(published_at);

CREATE INDEX IF NOT EXISTS idx_posts_account
ON posts(account_id);

CREATE TABLE IF NOT EXISTS investigation_posts (
    investigation_id INTEGER NOT NULL,
    post_id INTEGER NOT NULL,
    linked_at TEXT DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (investigation_id, post_id),

    FOREIGN KEY (investigation_id)
        REFERENCES investigations(investigation_id),

    FOREIGN KEY (post_id)
        REFERENCES posts(post_id)
);

CREATE INDEX IF NOT EXISTS idx_investigation_posts_post
ON investigation_posts(post_id);

CREATE INDEX IF NOT EXISTS idx_investigation_posts_investigation
ON investigation_posts(investigation_id);

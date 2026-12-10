CREATE TABLE snapshot (
    id TEXT PRIMARY KEY,
    row_count INTEGER NOT NULL CHECK (row_count >= 0)
);

CREATE TABLE source (
    snapshot_id TEXT NOT NULL REFERENCES snapshot(id),
    id TEXT NOT NULL,
    module TEXT NOT NULL,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('feed', 'discovery')),
    status TEXT NOT NULL CHECK (status IN ('pending_review', 'approved', 'disabled')),
    PRIMARY KEY (snapshot_id, id),
    UNIQUE (snapshot_id, name)
);

CREATE TABLE article (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL UNIQUE
);

CREATE TABLE observation (
    snapshot_id TEXT NOT NULL REFERENCES snapshot(id),
    article_id TEXT NOT NULL REFERENCES article(id),
    source_id TEXT,
    source_label TEXT NOT NULL,
    module TEXT NOT NULL,
    title TEXT NOT NULL,
    legacy_date TEXT NOT NULL,
    published_at TEXT,
    indexed_at TEXT,
    CHECK ((published_at IS NULL) != (indexed_at IS NULL)),
    FOREIGN KEY (snapshot_id, source_id) REFERENCES source(snapshot_id, id),
    PRIMARY KEY (snapshot_id, article_id)
);

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    kind TEXT NOT NULL,
    edition TEXT NOT NULL,
    official_reference TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,
    format TEXT NOT NULL,
    original BLOB NOT NULL,
    warnings TEXT NOT NULL,
    parser_version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sections (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id),
    kind TEXT NOT NULL,
    number TEXT NOT NULL,
    heading TEXT NOT NULL,
    chapter TEXT NOT NULL,
    text TEXT NOT NULL,
    source_spans TEXT NOT NULL,
    first_location INTEGER NOT NULL,
    warning TEXT NOT NULL,
    UNIQUE(document_id, kind, number)
);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    section_id INTEGER NOT NULL REFERENCES sections(id),
    start INTEGER NOT NULL,
    end INTEGER NOT NULL,
    location INTEGER NOT NULL,
    UNIQUE(section_id, start)
);
CREATE VIRTUAL TABLE IF NOT EXISTS chunk_search USING fts5(heading, body, tokenize='unicode61');
"""

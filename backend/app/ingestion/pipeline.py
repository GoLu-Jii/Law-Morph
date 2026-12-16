import hashlib
import json
from pathlib import Path

from ..config import CORPUS
from ..database.connection import connect
from .chunker import assemble
from .extractor import extract
from .parser import parse
from .processor import clean


def import_document(database, data, filename, title, kind, edition="Uploaded copy", official_reference=""):
    suffix = Path(filename).suffix.lower()
    if suffix not in {".pdf", ".html", ".htm"} or kind not in {"Rule", "Section"}:
        raise ValueError("Choose a PDF or HTML file and identify it as an Act or rules.")
    if not title.strip():
        raise ValueError("A document title is required.")
    digest = hashlib.sha256(data).hexdigest()
    with connect(database) as db:
        previous = db.execute("SELECT id FROM documents WHERE sha256=?", (digest,)).fetchone()
    if previous:
        return previous["id"], False
    is_html = suffix != ".pdf"
    sections, warnings = parse(clean(extract(data, suffix)), kind, is_html)
    with connect(database) as db:
        result = db.execute("""
            INSERT INTO documents(title, kind, edition, official_reference, sha256, format, original, warnings, parser_version)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1) ON CONFLICT(sha256) DO NOTHING
        """, (title.strip(), kind, edition, official_reference, digest, "html" if is_html else "pdf", data, json.dumps(warnings)))
        if not result.rowcount:
            return db.execute("SELECT id FROM documents WHERE sha256=?", (digest,)).fetchone()[0], False
        doc_id = result.lastrowid
        for section in sections:
            text, spans, chunks = assemble(section)
            section_id = db.execute("""
                INSERT INTO sections(document_id, kind, number, heading, chapter, text, source_spans, first_location, warning)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (doc_id, section.kind, section.number, section.title, section.chapter, text, json.dumps(spans),
                  spans[0][2], section.warning)).lastrowid
            if section.warning:
                continue
            locations = {start: page for start, _, page in spans}
            for start, end in chunks:
                chunk_id = db.execute("INSERT INTO chunks(section_id, start, end, location) VALUES (?, ?, ?, ?)",
                                      (section_id, start, end, locations[start])).lastrowid
                db.execute("INSERT INTO chunk_search(rowid, heading, body) VALUES (?, ?, ?)",
                           (chunk_id, section.title, text[start:end]))
        return doc_id, True


def seed(database):
    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    for entry in manifest:
        data = (CORPUS / entry["file"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError(f"Corpus checksum mismatch for {entry['file']}. Check the source edition.")
        import_document(database, data, entry["file"], entry["title"], entry["kind"],
                        entry["edition"], entry["official_reference"])

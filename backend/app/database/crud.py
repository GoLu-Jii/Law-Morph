import json

DOC_FIELDS = """
    d.id, d.title, d.kind, d.edition, d.official_reference, d.sha256, d.format,
    d.parser_version, d.warnings,
    (SELECT count(*) FROM sections s WHERE s.document_id=d.id) AS section_count
"""


def documents(db, doc_id=None):
    sql = f"SELECT {DOC_FIELDS} FROM documents d"
    params = ()
    if doc_id is not None:
        sql += " WHERE d.id=?"
        params = (doc_id,)
    rows = []
    for row in db.execute(sql + " ORDER BY d.id", params):
        item = dict(row)
        item["warnings"] = json.loads(item["warnings"])
        rows.append(item)
    return rows


def section_tree(db, doc_id):
    return [dict(row) for row in db.execute("""
        SELECT id, kind, number, heading, chapter, first_location, warning
        FROM sections WHERE document_id=? ORDER BY id
    """, (doc_id,))]


def section_detail(db, section_id):
    row = db.execute("""
        SELECT s.*, d.title AS document_title, d.edition, d.sha256, d.format
        FROM sections s JOIN documents d ON d.id=s.document_id WHERE s.id=?
    """, (section_id,)).fetchone()
    if row is None:
        return None
    item = dict(row)
    item["source_spans"] = json.loads(item["source_spans"])
    return item

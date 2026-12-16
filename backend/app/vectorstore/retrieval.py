import re

STOP = set("a an is are was be by for how what when who which the under of does do to it me say in as and or act rule section this its".split())
QUERY_FILLER = STOP | set("please tell explain describe states state says provide provides about says prescribe prescribes according on at can i that my from dpdp rules 2000 2021 2023 2025".split())
FIELDS = """
    SELECT c.id, c.start, c.end, c.location, s.id AS section_id, s.number, s.kind,
           s.heading, d.title, d.id AS document_id, d.format, d.sha256,
           substr(s.text, c.start+1, c.end-c.start) AS quote
    FROM chunks c JOIN sections s ON s.id=c.section_id JOIN documents d ON d.id=s.document_id
"""


def has_topic_match(question, row):
    # Day 1 is lexical. An explicit section number alone cannot support an unrelated topic.
    topic = re.sub(r"\b(?:section|rule)\s+\d+[a-z]*(?:\(\w+\))*", "", question.lower())
    topic = re.sub(r"\b(?:digital personal data protection|information technology)\s+(?:act|rules)\b", "", topic)
    terms = set(re.findall(r"[a-z]+", topic)) - QUERY_FILLER
    if not terms:
        return True
    words = set(re.findall(r"[a-z]+", (row["heading"] + " " + row["quote"]).lower()))
    return len(terms & words) >= max(1, (len(terms) + 2) // 3)


def retrieve(db, question, document_id):
    conditions = []
    params = []
    if document_id is not None:
        conditions.append("d.id=?")
        params.append(document_id)
    elif re.search(r"\b(dpdp|digital personal data protection)\b", question, re.I):
        conditions.append("d.title LIKE 'Digital Personal Data Protection%'")
    elif re.search(r"\b(IT (Act|Rules)|Information Technology)\b", question, re.I):
        conditions.append("d.title LIKE 'Information Technology%'")

    reference = re.search(r"\b(section|rule)\s+(\d+[a-z]*)\b", question, re.I)
    if reference:
        conditions.extend(["s.kind=?", "s.number=?"])
        params.extend([reference[1].title(), reference[2].upper()])

    where = " AND ".join(conditions) or "1"
    if reference and not document_id:
        count = db.execute(f"SELECT COUNT(DISTINCT document_id) FROM sections s JOIN documents d ON d.id=s.document_id WHERE {where}", params)
        if count.fetchone()[0] > 1:
            raise ValueError("Choose a document for this provision number.")

    words = [word for word in re.findall(r"[a-z0-9]+", question.lower()) if word not in STOP]
    words = list(dict.fromkeys(words))[:32]
    rows = []
    if words:
        query = " OR ".join(f'"{word}"' for word in words)
        rows = db.execute(FIELDS + f"""
            JOIN chunk_search ON chunk_search.rowid=c.id
            WHERE {where} AND chunk_search MATCH ? ORDER BY bm25(chunk_search, 1, 4), c.id LIMIT 5
        """, (*params, query)).fetchall()
    if reference:
        # A provision number may occur only in its first paragraph.
        lead = db.execute(FIELDS + f" WHERE {where} ORDER BY c.start LIMIT 1", params).fetchone()
        if lead and all(row["id"] != lead["id"] for row in rows):
            rows = [lead, *rows][:5]
    return [dict(row) for row in rows]

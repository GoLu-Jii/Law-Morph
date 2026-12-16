def citation(row):
    section = row["section_id"]
    start, end = row["start"], row["end"]
    source = f"/api/v1/documents/{row['document_id']}/source"
    if row["format"] == "pdf":
        source += f"#page={row['location']}"
    return {
        "document_id": row["document_id"], "sha256": row["sha256"], "section_id": section,
        "label": f"{row['title']}, {row['kind']} {row['number']}", "quote": row["quote"],
        "start": start, "end": end, "location": row["location"],
        "reader_url": f"/?section={section}&start={start}&end={end}", "source_url": source,
    }

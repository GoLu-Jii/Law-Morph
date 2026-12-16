from ..database.connection import connect
from ..vectorstore.retrieval import has_topic_match, retrieve
from .citations import citation
from .llm import select_passage, InvalidSelection


def ask(settings, question, document_id):
    with connect(settings.database) as db:
        if document_id and not db.execute("SELECT 1 FROM documents WHERE id=?", (document_id,)).fetchone():
            raise LookupError("Document not found.")
        rows = retrieve(db, question, document_id)
    # Present complete passages only. Long units remain readable in the section view.
    evidence = [row for row in rows if len(row["quote"]) <= 3500 and has_topic_match(question, row)]
    selected = select_passage(settings, question, evidence) if evidence else 0
    if not selected:
        return {"status": "not_found", "answer": "Not found in the loaded documents.",
                "citations": [], "closest": [citation(row) for row in rows[:3]]}
    if type(selected) is not int or not 1 <= selected <= len(evidence):
        raise InvalidSelection("The answer could not be linked to a retrieved passage.")
    item = citation(evidence[selected - 1])
    return {"status": "answered", "answer": item["quote"], "citations": [item], "closest": []}

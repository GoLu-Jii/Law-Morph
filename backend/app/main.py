from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from .config import MAX_UPLOAD, ROOT, Settings
from .database import crud
from .database.connection import connect, initialize
from .generation.generator import ask
from .generation.llm import InvalidSelection, ModelUnavailable
from .ingestion.pipeline import import_document, seed
from .schemas import Question

API = "/api/v1"


def create_app(settings=None):
    settings = settings or Settings.load()

    @asynccontextmanager
    async def lifespan(app):
        initialize(settings.database)
        seed(settings.database)
        yield

    app = FastAPI(title="Law-Morph", lifespan=lifespan)

    @app.get(API + "/health")
    def health():
        with connect(settings.database) as db:
            return {"status": "ready", "documents": db.execute("SELECT count(*) FROM documents").fetchone()[0],
                    "model": settings.model}

    @app.get(API + "/documents")
    def library():
        with connect(settings.database) as db:
            return crud.documents(db)

    @app.post(API + "/documents")
    def upload(file: Annotated[UploadFile, File()], title: Annotated[str, Form(min_length=1, max_length=240)],
               kind: Annotated[Literal["Section", "Rule"], Form()]):
        data = file.file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "The file exceeds the 12 MiB limit.")
        try:
            doc_id, created = import_document(settings.database, data, file.filename or "", title, kind)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"id": doc_id, "created": created}

    @app.get(API + "/documents/{doc_id}")
    def document(doc_id: int):
        with connect(settings.database) as db:
            rows = crud.documents(db, doc_id)
        if not rows:
            raise HTTPException(404, "Document not found.")
        return rows[0]

    @app.get(API + "/documents/{doc_id}/sections")
    def sections(doc_id: int):
        with connect(settings.database) as db:
            rows = crud.section_tree(db, doc_id)
        if not rows:
            raise HTTPException(404, "Document not found.")
        return rows

    @app.get(API + "/documents/{doc_id}/source")
    def source(doc_id: int):
        with connect(settings.database) as db:
            row = db.execute("SELECT original, format FROM documents WHERE id=?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Document not found.")
        if row["format"] == "pdf":
            return Response(row["original"], media_type="application/pdf")
        return Response(row["original"], media_type="application/octet-stream",
                        headers={"Content-Disposition": 'attachment; filename="source.html"', "X-Content-Type-Options": "nosniff"})

    @app.get(API + "/sections/{section_id}")
    def section(section_id: int):
        with connect(settings.database) as db:
            result = crud.section_detail(db, section_id)
        if not result:
            raise HTTPException(404, "Provision not found.")
        return result

    @app.post(API + "/research/ask")
    def research(request: Question):
        try:
            return ask(settings, request.question, request.document_id)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ModelUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except InvalidSelection as exc:
            raise HTTPException(502, str(exc)) from exc

    dist = ROOT / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="reader")
    return app


app = create_app()

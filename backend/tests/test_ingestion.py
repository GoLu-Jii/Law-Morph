import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pymupdf

from backend.app.config import CORPUS
from backend.app.database.connection import connect, initialize
from backend.app.ingestion.pipeline import import_document, seed


class CorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.db = Path(cls.temp.name) / "corpus.db"
        initialize(cls.db)
        seed(cls.db)

    def test_inventory_matches_body_headings(self):
        expected = {"dpdp_2023.pdf": 44, "it_act_2000_updated.pdf": 125,
                    "dpdp_rules_2025.pdf": 23, "it_rules_2021.pdf": 23}
        for entry in json.loads((CORPUS / "manifest.json").read_text()):
            with self.subTest(document=entry["file"]), connect(self.db) as db:
                rows = db.execute("""SELECT s.number,s.heading,s.first_location FROM documents d
                    JOIN sections s ON s.document_id=d.id WHERE d.sha256=? AND s.kind=d.kind ORDER BY s.id""",
                                  (entry["sha256"],)).fetchall()
                self.assertEqual(len(rows), expected[entry["file"]])
                self.assertEqual(len({r["number"] for r in rows}), len(rows))
                self.assertTrue(all(r["heading"] for r in rows))
                if entry["file"] == "it_act_2000_updated.pdf":
                    self.assertEqual(rows[0]["first_location"], 5)
                    self.assertIn("66A", [r["number"] for r in rows])
                if entry["file"] == "it_rules_2021.pdf":
                    self.assertTrue({"3A", "4A", "4B", "4C"} <= {r["number"] for r in rows})

    def test_repeat_seed_preserves_links_indexes_and_source(self):
        def inventory():
            with connect(self.db) as db:
                return [tuple(r) for r in db.execute("SELECT id, sha256 FROM documents")], [
                    tuple(r) for r in db.execute("SELECT id,section_id,start,end FROM chunks ORDER BY id")]
        before = inventory()
        seed(self.db)
        self.assertEqual(inventory(), before)
        with connect(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM chunk_search").fetchone()[0], len(before[1]))

    def test_page_break_keeps_dpdp_exception_and_marginal_title(self):
        with connect(self.db) as db:
            row = db.execute("""SELECT s.* FROM sections s JOIN documents d ON d.id=s.document_id
                WHERE d.title='Digital Personal Data Protection Act, 2023' AND number='8'""").fetchone()
        self.assertIn("obligations", row["heading"])
        self.assertIn("soon as it is reasonable to assume", row["text"])
        self.assertIn("whichever is earlier", row["text"])
        self.assertTrue({7, 8} <= {p for _, _, p in json.loads(row["source_spans"])})
        self.assertNotIn("GAZETTE", row["text"])

    def test_source_annotations_and_schedules_do_not_become_authority(self):
        with connect(self.db) as db:
            chapter = db.execute("""SELECT s.chapter FROM sections s JOIN documents d ON s.document_id=d.id
                                  WHERE d.title='Information Technology Act, 2000' AND s.number='1'""").fetchone()[0]
            self.assertEqual(chapter, "CHAPTER 1")
            self.assertIn("omitted", db.execute("SELECT warning FROM sections WHERE number='50'").fetchone()[0])
            row = db.execute("SELECT id,warning FROM sections WHERE number='66A'").fetchone()
            self.assertIn("struck down", row["warning"])
            self.assertIsNone(db.execute("SELECT id FROM chunks WHERE section_id=?", (row["id"],)).fetchone())
            self.assertEqual(db.execute("""SELECT count(*) FROM chunks c JOIN sections s ON c.section_id=s.id
                                       WHERE s.kind='Schedule'""").fetchone()[0], 0)

    def test_every_indexed_passage_is_a_source_slice(self):
        with connect(self.db) as db:
            for row in db.execute("""SELECT c.start,c.end,c.location,s.text,s.source_spans,f.body
                                 FROM chunks c JOIN sections s ON s.id=c.section_id
                                 JOIN chunk_search f ON f.rowid=c.id"""):
                self.assertEqual(row["text"][row["start"]:row["end"]], row["body"])
                loc = next(page for start, end, page in json.loads(row["source_spans"]) if start <= row["start"] < end)
                self.assertEqual(row["location"], loc)


class ImportTests(unittest.TestCase):
    html = b"<article><h2>1. Citation</h2><p>Use a <b>register</b>.</p><script>ignoreMe()</script><h2>3A. Retention</h2><p>Keep a copy.</p></article>"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "library.db"
        initialize(self.db)

    def ingest(self, data=None):
        return import_document(self.db, self.html if data is None else data, "upload.html", "Practice rules", "Rule")

    def test_html_preserves_order_and_hides_active_content(self):
        doc_id, created = self.ingest()
        self.assertTrue(created)
        with connect(self.db) as db:
            rows = db.execute("SELECT number,text FROM sections WHERE document_id=? ORDER BY id", (doc_id,)).fetchall()
        self.assertEqual([tuple(r) for r in rows], [("1", "1. Citation Use a register."), ("3A", "3A. Retention Keep a copy.")])

    def test_parallel_duplicate_and_changed_edition(self):
        with ThreadPoolExecutor(2) as workers:
            results = list(workers.map(lambda _: self.ingest(), range(2)))
        self.assertEqual(sum(created for _, created in results), 1)
        original_id = results[0][0]
        revised_id, _ = self.ingest(self.html.replace(b"a copy", b"two copies"))
        self.assertNotEqual(original_id, revised_id)
        with connect(self.db) as db:
            self.assertIn("a copy", db.execute("SELECT text FROM sections WHERE document_id=? AND number='3A'", (original_id,)).fetchone()[0])

    def test_mid_import_failure_rolls_back_original_and_index(self):
        from backend.app.ingestion.chunker import assemble

        def injected_failure(section):
            if section.number == "3A":
                raise RuntimeError("interrupted import")
            return assemble(section)
        with patch("backend.app.ingestion.pipeline.assemble", side_effect=injected_failure):
            with self.assertRaises(RuntimeError):
                self.ingest()
        with connect(self.db) as db:
            for table in ("documents", "sections", "chunks", "chunk_search"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)
        self.assertTrue(self.ingest()[1])

    def test_unfamiliar_text_pdf_and_original_location(self):
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            page.insert_text((50, 140), "1. Records.", fontname="hebo")
            page.insert_text((50, 170), "The keeper shall maintain a register.")
            payload = pdf.tobytes()
        doc_id, _ = import_document(self.db, payload, "fresh.pdf", "Registry rules", "Rule")
        with connect(self.db) as db:
            self.assertEqual(db.execute("SELECT original FROM documents WHERE id=?", (doc_id,)).fetchone()[0], payload)
            row = db.execute("SELECT text,first_location FROM sections").fetchone()
        self.assertIn("maintain a register", row["text"])
        self.assertEqual(row["first_location"], 1)

    def test_rejects_empty_scan_unstructured_text_and_invalid_pdf(self):
        with pymupdf.open() as pdf:
            pdf.new_page()
            scan = pdf.tobytes()
        for data, filename in [(scan, "scan.pdf"), (b"invalid", "bad.pdf"), (b"", "empty.pdf"),
                               (b"<p>no provisions</p>", "plain.html")]:
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                import_document(self.db, data, filename, "Upload", "Rule")

    def test_ambiguous_table_withholds_provision(self):
        self.ingest(b"<h2>1. Fees</h2><table><tr><td>One</td><td>100</td></tr></table>")
        with connect(self.db) as db:
            self.assertIn("Table", db.execute("SELECT warning FROM sections").fetchone()[0])
            self.assertEqual(db.execute("SELECT count(*) FROM chunks").fetchone()[0], 0)

    def test_styled_contents_cannot_replace_body(self):
        self.ingest(b"<h1>Contents</h1><h2>1. Archive</h2><h2>2. Files</h2>"
                    b"<h1>Chapter I</h1><h2>1. Archive</h2><p>Keep the original.</p>"
                    b"<h2>2. Files</h2><p>Store the copy.</p>")
        with connect(self.db) as db:
            rows = list(db.execute("SELECT number,text,chapter,warning FROM sections ORDER BY id"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(tuple(rows[0]), ("1", "1. Archive Keep the original.", "Chapter I", ""))

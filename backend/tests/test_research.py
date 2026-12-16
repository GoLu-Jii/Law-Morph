import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
from fastapi.testclient import TestClient

from backend.app.config import CORPUS, Settings
from backend.app.generation.llm import InvalidSelection, ModelUnavailable, select_passage
from backend.app.main import create_app


class ResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.settings = Settings(Path(temp.name) / "lib.sqlite3", "http://127.0.0.1:8081/v1", "law-morph")
        cls.client = TestClient(create_app(cls.settings))
        cls.client.__enter__()
        cls.addClassCleanup(cls.client.__exit__, None, None, None)
        cls.docs = cls.client.get("/api/v1/documents").json()
        cls.act = next(d for d in cls.docs if d["title"] == "Digital Personal Data Protection Act, 2023")

    def ask(self, question, **params):
        return self.client.post("/api/v1/research/ask", json={"question": question, **params})

    def test_reader_link_quote_and_original(self):
        with patch("backend.app.generation.generator.select_passage", return_value=1):
            result = self.ask("What is the short title under section 1?", document_id=self.act["id"]).json()
        self.assertEqual(result["status"], "answered")
        cite, = result["citations"]
        self.assertIn("Section 1", cite["label"])
        self.assertIn("may be called the Digital Personal Data Protection Act", result["answer"])
        self.assertEqual(cite["quote"], result["answer"])
        section = self.client.get(f"/api/v1/sections/{cite['section_id']}").json()
        self.assertEqual(section["text"][cite["start"]:cite["end"]], cite["quote"])
        self.assertEqual(section["sha256"], cite["sha256"])
        self.assertEqual(cite["location"], 1)
        source = self.client.get(cite["source_url"].split("#")[0])
        self.assertEqual(source.content, (CORPUS / "dpdp_2023.pdf").read_bytes())

    def test_document_scope_and_missing_reference(self):
        self.assertEqual(self.ask("What does section 1 say?").status_code, 422)
        with patch("backend.app.generation.generator.select_passage") as select:
            for question in ["What does section 999 say?", "What visa fee does section 1 prescribe for tourists?"]:
                self.assertEqual(self.ask(question, document_id=self.act["id"]).json()["status"], "not_found")
            select.assert_not_called()

    def test_model_refusal_shows_separate_closest_sections(self):
        with patch("backend.app.generation.generator.select_passage", return_value=0):
            reply = self.ask("What consent is required?", document_id=self.act["id"]).json()
        self.assertEqual(reply["status"], "not_found")
        self.assertEqual(reply["citations"], [])
        self.assertTrue(reply["closest"])

    def test_provider_error_is_distinct_from_a_refusal(self):
        for error, code in [(ModelUnavailable("Model offline"), 503), (InvalidSelection("Invalid output"), 502)]:
            with patch("backend.app.generation.generator.select_passage", side_effect=error):
                response = self.ask("What does section 4 say?", document_id=self.act["id"])
            self.assertEqual(response.status_code, code)
            self.assertNotIn("citations", response.json())

    def test_model_cannot_select_outside_evidence(self):
        with patch("backend.app.generation.generator.select_passage", return_value=9999):
            self.assertEqual(self.ask("What does section 1 say?", document_id=self.act["id"]).status_code, 502)

    def test_bad_requests_and_unknown_sources(self):
        self.assertEqual(self.ask("   ").status_code, 422)
        self.assertEqual(self.ask("Read section 4", document_id=9999).status_code, 404)
        for path in ["documents/9999", "documents/9999/sections", "documents/9999/source", "sections/99999"]:
            self.assertEqual(self.client.get("/api/v1/" + path).status_code, 404)
        response = self.client.post("/api/v1/documents", data={"title": "New", "kind": "Rule"},
                                    files={"file": ("bad.csv", b"text")})
        self.assertEqual(response.status_code, 422)

    def test_upload_browse_ask_and_download_html(self):
        html = b"<h2>1. Archive</h2><p>Keep records on paper.</p>"
        def upload():
            return self.client.post("/api/v1/documents", data={"title": "Archive rules", "kind": "Rule"},
                                    files={"file": ("archive.html", html)}).json()
        imported = upload()
        self.assertTrue(imported["created"])
        self.assertFalse(upload()["created"])
        doc_id = imported["id"]
        tree = self.client.get(f"/api/v1/documents/{doc_id}/sections").json()
        self.assertEqual(tree[0]["heading"], "Archive")
        with patch("backend.app.generation.generator.select_passage", return_value=1):
            reply = self.ask("How are archive records kept?", document_id=doc_id).json()
        self.assertIn("Keep records on paper", reply["answer"])
        original = self.client.get(reply["citations"][0]["source_url"])
        self.assertEqual(original.content, html)
        self.assertIn("attachment", original.headers["Content-Disposition"])

    def test_model_transport_validates_json_type_and_range(self):
        row = {"title": "Rules", "kind": "Rule", "number": "1", "quote": "Keep records.", "heading": "Archive"}
        for content in ['{"passage":-1}', '{"passage":2}', '{"passage":true}', '{"passage":"1"}', "text", "[]"]:
            response = Mock()
            response.json.return_value = {"choices": [{"message": {"content": content}}]}
            with self.subTest(content=content), patch("httpx.post", return_value=response), self.assertRaises(InvalidSelection):
                select_passage(self.settings, "Archive?", [row])
        with patch("httpx.post", side_effect=httpx.ConnectError("offline")), self.assertRaises(ModelUnavailable):
            select_passage(self.settings, "Archive?", [row])

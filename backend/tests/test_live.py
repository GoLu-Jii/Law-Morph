"""Run against a real model with LAW_MORPH_LIVE=1 after building the reader."""
import os
import socket
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path

import httpx
import uvicorn

from backend.app.config import ROOT, Settings
from backend.app.main import create_app


@unittest.skipUnless(os.getenv("LAW_MORPH_LIVE") == "1", "Set LAW_MORPH_LIVE=1 for browser and local model checks")
class LiveResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (ROOT / "frontend/dist/index.html").exists():
            raise RuntimeError("Build the frontend before the live test.")
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        app = create_app(replace(Settings.load(), database=Path(temp.name) / "live.db"))
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        cls.addClassCleanup(sock.close)
        cls.url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()

        def shutdown():
            server.should_exit = True
            thread.join(timeout=10)
        cls.addClassCleanup(shutdown)
        for _ in range(120):
            if server.started:
                break
            time.sleep(.1)
        else:
            raise RuntimeError("Test application did not start.")

    def test_browser_question_to_highlighted_source(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel=os.getenv("LAW_MORPH_BROWSER", "msedge"))
            try:
                page = browser.new_page()
                page.goto(self.url)
                page.get_by_role("button", name="Find cited answer").click()
                link = page.get_by_role("link", name="Digital Personal Data Protection Act, 2023, Section 1", exact=True)
                with page.expect_popup(timeout=65000) as opened:
                    link.click(timeout=65000)
                reader = opened.value
                quote = reader.locator("mark").inner_text()
                self.assertIn("may be called the Digital Personal Data Protection Act, 2023", quote)
                self.assertEqual(quote, page.locator(".statute").inner_text())
                pdf_link = reader.get_by_role("link", name="Open original PDF · page 1").get_attribute("href")
                response = reader.request.get(self.url + pdf_link)
                self.assertTrue(response.body().startswith(b"%PDF"))
            finally:
                browser.close()

    def test_supported_and_unsupported_questions(self):
        docs = httpx.get(self.url + "/api/v1/documents").json()
        act = next(d for d in docs if d["title"] == "Information Technology Act, 2000")
        for question, status in [("What does section 4 say about legal recognition of electronic records?", "answered"),
                                 ("What visa fee does section 4 prescribe for foreign tourists?", "not_found")]:
            with self.subTest(question=question):
                response = httpx.post(self.url + "/api/v1/research/ask", timeout=65,
                                      json={"question": question, "document_id": act["id"]})
                response.raise_for_status()
                result = response.json()
                self.assertEqual(result["status"], status)
                if status == "answered":
                    self.assertIn("accessible so as to be usable for a subsequent reference", result["answer"])
                    self.assertTrue(result["citations"][0]["label"].endswith("Section 4"))
                else:
                    self.assertEqual(result["citations"], [])
                    self.assertTrue(result["closest"])

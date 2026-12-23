import json
import os
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from backend import server

class LocalApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        for name, val in {"DATA_DIR": root, "DB_PATH": root / "test.db", "HERMES_SKILLS_DIR": root / "exports", "INBOX_DIR": root / "inbox"}.items():
            p = patch.object(server, name, val); p.start(); self.addCleanup(p.stop)
        p = patch.dict(os.environ, {"GROQ_API_KEY": "", "OPENAI_API_KEY": "", "WEBHOOK_SECRET": ""}); p.start(); self.addCleanup(p.stop)
        server.init_db()
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), server.CompanyBrainHandler)
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.base = f"http://127.0.0.1:{self.http.server_port}"

    def request(self, path, payload=None, headers=None):
        req = urllib.request.Request(self.base + path, data=None if payload is None else json.dumps(payload).encode(), headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=4) as resp:
                return resp.status, json.load(resp)
        except urllib.error.HTTPError as exc:
            return exc.code, json.load(exc)

    def test_ingest_review_export(self):
        status, data = self.request("/api/ingest", {"title":"Client onboarding", "content":"Check scope.\nAlways require approval.", "source_type":"sop"})
        self.assertEqual(status, 201)
        item = data["skill"]
        self.assertEqual(item["status"], "pending")
        self.assertFalse(server.HERMES_SKILLS_DIR.exists())
        status, data = self.request(f"/api/skills/{item['id']}/approve", {})
        self.assertEqual(status, 200)
        self.assertEqual(data["skill"]["status"], "approved")
        path = server.HERMES_SKILLS_DIR / "client-onboarding" / "SKILL.md"
        self.assertTrue(path.is_file())
        text = path.read_text()
        self.assertIn("name: client-onboarding", text)
        self.assertIn("Always require approval.", text)

    def test_webhook_defaults_disabled(self):
        status, _ = self.request("/api/webhook/ingest", {"content":"test"})
        self.assertEqual(status, 503)
        with patch.dict(os.environ, {"WEBHOOK_SECRET":"test-secret"}):
            self.assertEqual(self.request("/api/webhook/ingest", {"content":"test"})[0], 401)
            self.assertEqual(self.request("/api/webhook/ingest", {"content":"test"}, {"X-Webhook-Secret":"test-secret"})[0], 201)

if __name__ == "__main__":
    unittest.main()

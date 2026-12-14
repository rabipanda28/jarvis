import http.client, json, os, sys, tempfile, threading, unittest
from pathlib import Path
os.environ["AUDIT_LOG"] = str(Path(tempfile.mkdtemp()) / "a.jsonl")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=cls.s.serve_forever, daemon=True).start()
        cls.host = f"127.0.0.1:{cls.s.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown(); cls.s.server_close()

    def post(self, path, body, **over):
        h = {"Host": self.host, "Origin": f"http://{self.host}", "X-Token": server.TOKEN, **over}
        c = http.client.HTTPConnection(self.host)
        c.request("POST", path, json.dumps(body), h)
        r = c.getresponse(); return r.status, json.loads(r.read())

    def test_hostile_requests_refused(self):
        for over in ({"Origin": "http://evil.example"}, {"X-Token": "no"},
                     {"Host": "evil.example", "Origin": "http://evil.example"}):
            self.assertEqual(self.post("/api/ask", {"text": "hi"}, **over)[0], 403)
        c = http.client.HTTPConnection(self.host)
        c.request("GET", "/", headers={"Host": "evil.example"})
        self.assertEqual(c.getresponse().status, 403)

    def test_approval_is_single_use(self):
        card = self.post("/api/ask", {"text": "fix it"})[1]["approval"]
        self.assertIn("Approved", self.post("/api/approve", {"id": card["id"], "approve": True})[1]["result"])
        self.assertIn("no longer valid", self.post("/api/approve", {"id": card["id"], "approve": True})[1]["result"])

    def test_new_request_withdraws_card(self):
        card = self.post("/api/ask", {"text": "fix it"})[1]["approval"]
        self.post("/api/ask", {"text": "why lag"})
        self.assertIn("no longer valid", self.post("/api/approve", {"id": card["id"], "approve": True})[1]["result"])

    def test_policy(self):
        self.assertEqual(self.post("/api/ask", {"text": "push it"})[1]["steps"][0]["decision"], "deny")
        self.assertEqual(server.policy("Read", ".env"), "deny")
        self.assertEqual(server.policy("WebFetch", "x"), "deny")

    def test_no_path_traversal(self):
        c = http.client.HTTPConnection(self.host)
        c.request("GET", "/../server.py")
        self.assertEqual(c.getresponse().status, 404)


if __name__ == "__main__":
    unittest.main()

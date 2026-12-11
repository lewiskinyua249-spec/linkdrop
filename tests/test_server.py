import json
import http.client
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen


_temp_dir = tempfile.TemporaryDirectory()
os.environ["SHORTENER_DB"] = os.path.join(_temp_dir.name, "test.sqlite3")

import server


class ShortenerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.initialize_db()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ShortenerHandler)
        cls.base_url = "http://127.0.0.1:{}".format(cls.httpd.server_port)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join()
        _temp_dir.cleanup()

    def post_link(self, payload):
        request = Request(
            self.base_url + "/api/links",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        return urlopen(request)

    def test_create_and_redirect_increments_click_count(self):
        created = json.loads(
            self.post_link(
                {"url": "https://example.com/a/long/path?hello=world", "alias": "test-link"}
            ).read()
        )
        self.assertEqual(created["code"], "test-link")
        self.assertEqual(created["short_url"], self.base_url + "/test-link")
        connection = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port)
        connection.request("GET", "/test-link")
        response = connection.getresponse()
        self.assertEqual(response.status, 302)
        self.assertEqual(response.getheader("Location"), "https://example.com/a/long/path?hello=world")
        response.read()
        connection.close()
        links = json.loads(urlopen(self.base_url + "/api/links").read())
        self.assertEqual(links[0]["clicks"], 1)

    def test_generates_a_shareable_code_when_alias_is_omitted(self):
        created = json.loads(self.post_link({"url": "https://example.com"}).read())
        self.assertRegex(created["code"], r"^[A-Za-z0-9_-]{7}$")
        self.assertEqual(created["short_url"], self.base_url + "/" + created["code"])

    def test_rejects_non_http_urls_and_duplicate_aliases(self):
        with self.assertRaises(HTTPError) as invalid:
            self.post_link({"url": "javascript:alert(1)"})
        self.assertEqual(invalid.exception.code, 400)
        with self.assertRaises(HTTPError) as invalid_port:
            self.post_link({"url": "https://example.com:99999"})
        self.assertEqual(invalid_port.exception.code, 400)
        self.post_link({"url": "https://example.com", "alias": "unique"})
        with self.assertRaises(HTTPError) as duplicate:
            self.post_link({"url": "https://example.org", "alias": "unique"})
        self.assertEqual(duplicate.exception.code, 409)

    def test_serves_homepage(self):
        response = urlopen(self.base_url + "/")
        self.assertIn("text/html", response.headers["Content-Type"])
        self.assertIn(b"Long story?", response.read())

    def test_health_check_and_public_base_url(self):
        health = json.loads(urlopen(self.base_url + "/healthz").read())
        self.assertEqual(health, {"status": "ok"})
        with patch.object(server, "PUBLIC_BASE_URL", "https://links.example.com"):
            created = json.loads(self.post_link({"url": "https://example.com"}).read())
        self.assertTrue(created["short_url"].startswith("https://links.example.com/"))


if __name__ == "__main__":
    unittest.main()

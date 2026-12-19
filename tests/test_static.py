import tempfile
import unittest
from pathlib import Path

from roboweb.errors import HTTPError
from roboweb.server import static_route


class TestStatic(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_static_files(self):
        files = [
            ("/", "index.html", "text/html"),
            ("/style.css", "style.css", "text/css"),
            ("/app.js", "app.js", "application/javascript"),
        ]

        for path, filename, mime in files:
            with self.subTest(path=path):
                (self.root / filename).write_bytes(b"test")

                response = static_route(path, self.root)

                self.assertEqual(response.status, 200)
                self.assertEqual(response.body, b"test")
                self.assertEqual(
                    response.headers["Content-Type"],
                    f"{mime}; charset=utf-8",
                )

    def test_missing_file(self):
        with self.assertRaises(HTTPError) as ctx:
            static_route("/", self.root)

        self.assertEqual(ctx.exception.status, 404)

    def test_forbidden_path(self):
        with self.assertRaises(HTTPError) as ctx:
            static_route("/../secret.txt", self.root)

        self.assertEqual(ctx.exception.status, 404)

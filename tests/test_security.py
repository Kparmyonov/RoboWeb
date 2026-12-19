import unittest

from roboweb.errors import HTTPError
from roboweb.request import Request
from roboweb.server import validate_request


class TestSecurity(unittest.TestCase):

    def setUp(self):
        self.headers = {
            "host": "127.0.0.1:8080",
            "origin": "http://127.0.0.1:8080",
            "x-roboweb": "1",
            "content-type": "application/json",
        }


    def check_request(self, method, headers, body=b""):
        request = Request(method, "/", headers, body, {})
        validate_request(request)


    def test_valid_requests(self):
        for method in ("GET", "POST", "DELETE"):
            with self.subTest(method=method):
                self.check_request(method, self.headers)


    def test_invalid_host(self):
        headers = self.headers | {"host": "example.com"}

        with self.assertRaises(HTTPError) as ctx:
            self.check_request("GET", headers)

        self.assertEqual(ctx.exception.status, 403)


    def test_missing_security_headers(self):
        for name in ("origin", "x-roboweb"):
            for method in ("POST", "DELETE"):
                with self.subTest(name=name, method=method):
                    headers = self.headers.copy()
                    del headers[name]

                    with self.assertRaises(HTTPError) as ctx:
                        self.check_request(method, headers)

                    self.assertEqual(ctx.exception.status, 403)


    def test_invalid_security_headers(self):
        cases = {
            "origin": "http://example.com",
            "x-roboweb": "0",
        }

        for name, value in cases.items():
            with self.subTest(name=name):
                headers = self.headers | {name: value}

                with self.assertRaises(HTTPError) as ctx:
                    self.check_request("POST", headers)

                self.assertEqual(ctx.exception.status, 403)


    def test_invalid_content_type(self):
        headers = self.headers | {"content-type": "text/plain"}

        with self.assertRaises(HTTPError) as ctx:
            self.check_request("POST", headers)

        self.assertEqual(ctx.exception.status, 400)


    def test_delete_with_body(self):
        with self.assertRaises(HTTPError) as ctx:
            self.check_request("DELETE", self.headers, b"{}")

        self.assertEqual(ctx.exception.status, 400)

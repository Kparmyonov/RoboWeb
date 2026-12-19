import unittest

from roboweb.errors import HTTPError
from roboweb.router import Router


def handler(request, **kwargs):
    pass


class TestRouter(unittest.TestCase):

    def setUp(self):
        self.router = Router()
        self.router.add("GET", "/robots", handler)
        self.router.add("GET", "/robots/{id:int}", handler)


    def test_static_route(self):
        self.assertEqual(
            self.router.resolve("GET", "/robots"),
            (handler, {}),
        )


    def test_dynamic_route(self):
        self.assertEqual(
            self.router.resolve("GET", "/robots/42"),
            (handler, {"id": 42}),
        )


    def test_route_errors(self):
        cases = [
            ("GET", "/unknown", 404),
            ("GET", "/robots/abc", 404),
            ("POST", "/robots/42", 405),
        ]

        for method, path, status in cases:
            with self.subTest(method=method, path=path):
                with self.assertRaises(HTTPError) as ctx:
                    self.router.resolve(method, path)

                self.assertEqual(ctx.exception.status, status)


    def test_duplicate_route(self):
        with self.assertRaises(ValueError):
            self.router.add("GET", "/robots", handler)

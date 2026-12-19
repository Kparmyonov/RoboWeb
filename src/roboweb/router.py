import re

from roboweb.errors import HTTPError


class Router:
    def __init__(self):
        self.routes = {}

    def add(self, method, pattern, handler):
        key = (method.upper(), pattern)

        if key in self.routes:
            raise ValueError(f"Duplicate route: {key}")

        regex = re.sub(
            r"\\\{(\w+):int\\\}",
            r"(?P<\1>[0-9]+)",
            re.escape(pattern),
        )

        self.routes[key] = (re.compile(regex), handler)

    def resolve(self, method, path):
        path_found = False

        for (route_method, _), (regex, handler) in self.routes.items():
            match = regex.fullmatch(path)

            if match is None:
                continue

            path_found = True

            if route_method == method.upper():
                params = {
                    name: int(value)
                    for name, value in match.groupdict().items()
                }
                return handler, params

        if path_found:
            raise HTTPError(405, "Method Not Allowed")

        raise HTTPError(404, "Not Found")

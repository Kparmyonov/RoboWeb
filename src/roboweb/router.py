import re

from roboweb.errors import HTTPError


class Router:
    def __init__(self):
        self.routes = []


    def add(self, method, pattern, handler):
        method = method.upper()

        for route in self.routes:
            if route["method"] == method and route["pattern"] == pattern:
                raise ValueError(f"Duplicate route: {method} {pattern}")

        regex = ""
        converters = {}
        last = 0

        for match in re.finditer(r"\{(\w+):int\}", pattern):
            name = match.group(1)

            regex += re.escape(pattern[last:match.start()])
            regex += f"(?P<{name}>[0-9]+)"

            converters[name] = int
            last = match.end()

        regex += re.escape(pattern[last:])

        self.routes.append({
            "method": method,
            "pattern": pattern,
            "regex": re.compile(regex),
            "converters": converters,
            "handler": handler,
        })


    def resolve(self, method, path):
        method = method.upper()
        path_found = False

        for route in self.routes:
            match = route["regex"].fullmatch(path)

            if match is None:
                continue

            path_found = True

            if route["method"] != method:
                continue

            kwargs = {
                name: route["converters"][name](value)
                for name, value in match.groupdict().items()
            }

            return route["handler"], kwargs

        if path_found:
            raise HTTPError(405, "Method Not Allowed")

        raise HTTPError(404, "Not Found")

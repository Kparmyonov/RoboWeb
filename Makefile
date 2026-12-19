PYTHON ?= python3
.PHONY: install test check demo run
install:
	$(PYTHON) -m pip install -e '.[dev]'
test:
	$(PYTHON) -m pytest -q
check:
	$(PYTHON) -m compileall -q src examples tests
	node --check examples/robot_cell/static/app.js
demo:
	$(PYTHON) -m http.server 8080 --bind 127.0.0.1 --directory examples/robot_cell/static
run:
	$(PYTHON) -m examples.robot_cell.app

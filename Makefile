.PHONY: install test lint demo

PYTHON ?= python3
PYTEST ?= $(shell if $(PYTHON) -m pytest --version >/dev/null 2>&1; then echo "$(PYTHON) -m pytest"; elif command -v uv >/dev/null 2>&1; then echo "uv run --no-project --offline --with pytest pytest"; else echo "pytest"; fi)

install:
	$(PYTHON) -m pip install -e ".[dev]"

test:
	$(PYTEST) -q

lint:
	$(PYTHON) -m py_compile tracegrade.py make_traces.py scripts/check_hygiene.py tests/*.py
	$(PYTHON) -c "import ast, glob; [ast.parse(open(p, encoding='utf-8').read(), filename=p) for p in ['tracegrade.py', 'make_traces.py', 'scripts/check_hygiene.py', *sorted(glob.glob('tests/*.py'))]]"
	$(PYTHON) scripts/check_hygiene.py

demo:
	$(PYTHON) make_traces.py
	$(PYTHON) tracegrade.py --traces data/traces.jsonl --out out

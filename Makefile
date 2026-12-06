PY ?= python3
SOURCE ?= fixtures/shopcart

.PHONY: help install test generate report replay evaluate demo serve clean

help:
	@grep -E '^[a-z-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-12s\033[0m %s\n",$$1,$$2}'

install:   ## install runtime dependencies
	$(PY) -m pip install -r requirements.txt

test:      ## run VeriForge's own test suite
	$(PY) -m pytest tests/ -q

generate:  ## run the full factory over $(SOURCE)
	$(PY) -m veriforge generate $(SOURCE)

report:    ## print the latest run's validation report
	$(PY) -m veriforge report

replay:    ## re-execute the latest run's stored artefacts
	$(PY) -m veriforge replay

demo:      ## full demonstration: generate, replay, evaluate reference + partial candidates
	$(PY) scripts/demo.py

prove:     ## print the RAW pytest output behind one challenge's validation claim
	$(PY) scripts/prove_one_challenge.py

audit:     ## reproduce the release audit: clean-venv test suite + full pipeline
	$(PY) -m pytest tests/
	$(PY) -m veriforge generate
	$(PY) -m veriforge replay

serve:     ## start the dashboard on http://127.0.0.1:8000
	$(PY) -m uvicorn web.server:app --port 8000

clean:     ## remove caches (keeps runs/)
	find . -name __pycache__ -type d -prune -exec rm -rf {} + ; rm -rf .pytest_cache

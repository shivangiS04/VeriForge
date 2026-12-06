PY ?= python3
SOURCE ?= fixtures/shopcart

.PHONY: help install test generate report replay evaluate demo serve clean \
	harbor-setup harbor-doctor harbor-propose harbor-generate harbor-lint harbor-nop \
	harbor-oracle harbor-replay harbor-report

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

# ---- Harbor v0.25.x task factory (pallets/click @ approved baseline) -------------
# Every harbor-* target sources scripts/harbor_env.sh (docker client + private config).
HPY ?= python3.12
HENV = . scripts/harbor_env.sh &&
APPROVED_SHA = 57d9ac6c2cf793217c7d7b5386281539f17d701c

harbor-setup:    ## create .venv-harbor with harbor==0.25.* (Python 3.12+)
	$(HPY) -m venv .venv-harbor
	.venv-harbor/bin/python -m pip install --upgrade pip
	.venv-harbor/bin/python -m pip install "harbor==0.25.*"
	.venv-harbor/bin/harbor --version

harbor-doctor:   ## check Harbor 0.25.x + Docker
	$(HENV) $(PY) -m veriforge harbor doctor

harbor-propose:  ## proposals + screening against the approved baseline (no build)
	$(HENV) $(PY) -m veriforge harbor propose --count 5

harbor-generate: ## full factory: 5 tasks, local proof, mutation, lint, harbor nop/oracle
	$(HENV) $(PY) -m veriforge generate --format harbor --repository pallets/click \
		--base-commit $(APPROVED_SHA) --count 5 --output datasets/veriforge

harbor-lint:     ## harbor lint (default + ALL) and Harbor's TaskConfig loader
	$(HENV) $(PY) -m veriforge harbor lint
	$(HENV) $(PY) -m veriforge harbor lint --all

harbor-nop:      ## harbor run -a nop on every task (expect reward 0.0)
	$(HENV) $(PY) -m veriforge harbor run --agent nop

harbor-oracle:   ## harbor run -a oracle on every task (expect reward 1.0)
	$(HENV) $(PY) -m veriforge harbor run --agent oracle

harbor-replay:   ## regenerate packages byte-for-byte + re-prove rewards (add --harbor for Harbor runs)
	$(HENV) $(PY) -m veriforge harbor replay

harbor-report:   ## print the latest Harbor factory REPORT.md
	$(PY) -m veriforge harbor report

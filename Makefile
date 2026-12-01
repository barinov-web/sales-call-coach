PY ?= python3
VENV = .venv
BIN = $(VENV)/bin

.PHONY: setup test eval demo site serve clean

setup:            ## create .venv and install the package with test tools
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q -e ".[dev]"

test:             ## offline unit tests, no keys
	$(BIN)/pytest -q

eval:             ## re-score the 140 held-out calls from saved model outputs and check the quality bar
	$(BIN)/scc score --brain replay --replay-from test-sonnet-5-5 --run replay-check --split test
	$(BIN)/scc eval --run replay-check --split test --min-kappa 0.6

site:             ## rebuild the static demo from saved results
	$(BIN)/scc build-site

serve: site       ## open the demo at http://localhost:8000
	cd site && $(PY) -m http.server 8000

clean:
	rm -rf results/runs/replay-check results/evals/replay-check*.json work

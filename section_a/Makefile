# On Windows without GNU make use: mingw32-make eval   (or run the two python commands below)
PY ?= python
export DATA_DB ?= data/kosh.db
export DOCS_DIR ?= data/docs

.PHONY: data run eval test
data:
	$(PY) data_gen.py

run:
	$(PY) -m app.run --input data/eval_cases.jsonl --output out/eval

eval: run
	$(PY) -m eval.run_eval --pred out/eval --expected data/eval_expected.jsonl --save eval/results.json

test:
	$(PY) -m pytest -q tests

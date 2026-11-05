PYTHON ?= python3

.PHONY: install test demo eval data

install:  ## Install test dependencies (the app itself is standard library only)
	$(PYTHON) -m pip install -r requirements-dev.txt

test:  ## Unit tests
	$(PYTHON) -m pytest

demo:  ## Incident, data-gap and quiet mornings; a lying narrator; actions
	$(PYTHON) -m opscenter.demo

eval:  ## Detection, faithfulness, lying narrators, actions, model input
	$(PYTHON) eval.py

data:  ## Regenerate the fictional ticket data (deterministic)
	$(PYTHON) -m opscenter.datagen

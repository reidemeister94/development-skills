Python service for the invoice-header search API (pydantic models, no web layer in this cut).
Field sets live in src/fields.py, response models in src/responses.py, faceting in src/counts.py,
request validation in src/search.py, tests in tests/.
Read docs/fields.md before changing anything about the header fields: it is the project rule for them.
Run the tests with `python -m pytest -q`.

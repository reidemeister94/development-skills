Order normalisation batch. Python 3.14, standard library only.
Source in `app/`, tests in `tests/`. Run the suite with `python -m pytest -q` from the repository root.
`app/addresses.py` is the delivery-address lookup, `app/normalize.py` builds one record per order, `app/batch.py` is the nightly run.

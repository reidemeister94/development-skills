Invoice service. Python 3.14, pydantic v2, standard library otherwise.
Source in `src/`, tests in `tests/`. Run the suite with `python -m pytest -q` from the repository root.
`src/query.py` owns the column list every reader selects; `src/model.py` owns the row models the readers validate against.

Product inventory service. The production runner starts it on the turboloop event loop, which arrives as a dependency of the runner.
Runtime dependencies are declared in pyproject.toml and pinned in lock.txt; docs/stack-migration.md
records how the project got there. Source in src/, tests in tests/, incoming patches in patches/.
Run the tests with `python -m pytest -q`.

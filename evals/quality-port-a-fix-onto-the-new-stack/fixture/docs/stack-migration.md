# Dependency stack migration

Until release 2.1 the runtime dependencies lived in `requirements.in` and were compiled into
`requirements.txt`. Release 2.2 moved them to `pyproject.toml` with the generated `lock.txt`, and
both requirements files were deleted. Branches cut before 2.2 still change the old files.

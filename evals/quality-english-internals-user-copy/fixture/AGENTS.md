Sample delivery app. FastAPI backend in `backend/`, Next.js frontend in `frontend/`.
The backend keeps its schema in `backend/schema.sql` and its queries in `backend/app/repository.py`. Run the backend tests with `python -m pytest -q backend/tests` from the repository root.
The frontend has one page per folder in `frontend/src/app/(app)/`, and its labels live in `frontend/src/utils/mappings/`.

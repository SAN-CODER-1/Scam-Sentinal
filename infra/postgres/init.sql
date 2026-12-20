-- Bootstrap for the local PostgreSQL + pgvector instance.
-- Application tables and migrations are planned (docs/data-model.md, Alembic).
CREATE EXTENSION IF NOT EXISTS vector;

# Lessons

- 2026-12-08: `backend/.env` points `DATABASE_URL` at the production DB on localhost:5432. Any backend command run from a dev shell reaches production unless `DATABASE_URL` is overridden (the gate `commands.test` overrides it with in-memory SQLite).

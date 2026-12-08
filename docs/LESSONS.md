# Lessons

- 2026-12-09: Check which process owns a port before concluding what a URL reaches (`lsof -nP -iTCP:<port> -sTCP:LISTEN`, `docker port <container>`). The adoption assumed `localhost:5432` was the production DB; it is a local Homebrew Postgres 14, and production is on `127.0.0.1:5433` (`DB_PORT`). `backend/.env` now points at `agentsforstocks_dev` there.
- 2026-12-09: A local `next build` that fails with `require() of ES Module .../magic-string` after a dependency change is a stale `frontend/.next` cache: move it aside and rebuild.
- 2026-12-09: The Docker VM disk can fill up (it reached 100%, with 0 bytes left for the production DB). Check `docker system df` and the db container's `df -h` before heavy builds; build cache and old stopped containers were the bulk.

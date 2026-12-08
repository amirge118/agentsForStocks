<div dir="rtl">

# Toolchain

שכבות: python, node-typescript, postgres, docker, github-actions, shell. נבדק לאחרונה: 2026-12-08.

כל כלי gate מחובר ל-`commands.*` ב-`.claude/dev-team.json`. הכלים של ה-backend רצים מתוך `backend/.venv`, ושל ה-frontend מתוך `frontend/node_modules`.

| Layer | Tool | Purpose | Status | Runs as | Command |
|---|---|---|---|---|---|
| python | ruff | lint ודפוסי באגים | מותקן 0.17.4 (venv) | gate (`commands.lint`) | `python -B -m ruff check --no-cache app tests scripts alembic evals` |
| python | black | פורמט | מותקן 26.10.1 (venv) | gate (`commands.lint`) | `python -B -m black --check ...` |
| python | pytest + pytest-cov | בדיקות, coverage של 80% לפחות | מותקן 9.2.0 (venv) | gate (`commands.test`) | `DATABASE_URL=sqlite+aiosqlite:///:memory: python -B -m pytest -p no:cacheprovider` |
| python | bandit | דפוסי אבטחה | מותקן 1.9.4 (venv) | gate (`commands.security_scan`) | `python -B -m bandit -q -r app` |
| python | pip-audit | פגיעויות בתלויות | מותקן 2.10.1 (venv) | gate (`commands.security_scan`) | `python -B -m pip_audit -r requirements-dev.txt` |
| node-typescript | tsc | בדיקת טיפוסים, כולל חוזה Zod מול OpenAPI | node_modules | gate (`commands.typecheck`) | `npm run typecheck` |
| node-typescript | eslint | lint | node_modules | gate (`commands.lint`) | `npm run lint` |
| node-typescript | jest | בדיקות יחידה | node_modules | gate (`commands.test`) | `npm test` |
| node-typescript | playwright | e2e | node_modules | gate (`commands.e2e`) | `npm run test:e2e` |
| node-typescript | npm audit | פגיעויות בתלויות production | npm 10.9.0 | gate (`commands.security_scan`) | `npm audit --omit=dev --audit-level=moderate` |
| github-actions | actionlint | תחביר workflows ו-shellcheck על שלבי run | הותקן 1.7.12 (brew, 2026-12-08) | gate (`commands.lint`) | `actionlint` |
| github-actions | zizmor | אבטחת workflows | הותקן 1.33.1 (brew, 2026-12-08) | gate (`commands.security_scan`) | `zizmor --offline .github/workflows` |
| docker | hadolint | lint ל-Dockerfiles | הותקן 2.16.1 (brew, 2026-12-08) | gate (`commands.lint`) | `hadolint backend/Dockerfile frontend/Dockerfile` |
| docker | trivy | פגיעויות ב-images | מותקן 0.77.0 | on-demand | `trivy image <ref>` |
| shell | shellcheck | ניתוח סקריפטים | מותקן 0.12.0 | gate (`commands.lint`) | `shellcheck infra/backup/backup.sh infra/deploy/*.sh` |
| postgres | alembic check | המודלים תואמים ל-migrations | venv | CI בלבד (מול postgres:16 זמני) | `alembic upgrade head && alembic check && alembic downgrade base` |
| all | gitleaks | סריקת סודות | מותקן 8.30.1 | on-demand | `gitleaks detect --no-banner` |

## Environment checks
| Environment | Check | Command | Who runs it | Approval |
|---|---|---|---|---|
| production (Docker במק) | בדיקת מוכנות: מפתחות וחיבוריות | `python -m scripts.preflight` | backend | נדרש אישור המשתמש |
| production (Docker במק) | כל הסוכנים על כמה סמלים | `sh infra/deploy/verify.sh ...` | backend | נדרש אישור המשתמש |

## Rejected or deferred
| Tool | Layer | Reason | Revisit when |
|---|---|---|---|
| mypy | python | הפרויקט לא אימץ type checker ב-Python, וב-CI אין כזה | ADR שמאמץ אותו |
| squawk | postgres | ה-migrations נבדקים ב-CI עם `alembic check` ו-downgrade | migration שנוגע בטבלה גדולה |
| Postgres tests locally | postgres | דורש `TEST_POSTGRES_URL` ל-DB זמני; ה-DB המקומי הוא production | DB בדיקות נפרד מקומי |

</div>

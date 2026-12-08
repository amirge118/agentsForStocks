<div dir="rtl">

# Test plan

מקור: סקירת פערי בדיקות של qa-engineer באימוץ, 2026-12-08 (קריאה בלבד, בלי mutation testing). הספירות נבדקו מול הטבלה: 22 פערים, 3 high, 15 medium, 4 low.

## מצב קיים (baseline)
- **Backend:** 821 passed, 7 skipped, coverage 96.19% (gate 80%). כל 7 ה-skips ב-`backend/tests/integration/test_postgres.py` (אין `TEST_POSTGRES_URL` מקומית; CI מריץ מול postgres:16).
- **Frontend:** jest, 19 suites ו-169 tests; tsc ו-eslint עוברים.
- **E2E:** 12 specs ב-Playwright, כולם עם API מדומה בדפדפן. לא הורץ מקומית כי `frontend/.env.local` מצביע על ה-API של production.

## פירמידה
1. **Unit ו-integration על SQLite:** ברירת המחדל, מהירה.
2. **Integration על Postgres:** חובה ב-CI לכל מה שתלוי בהתנהגות של Postgres: advisory locks, `Numeric`, upserts, migrations.
3. **E2E:** specs עם API מדומה, ועוד smoke אחד מול ה-stack ב-compose (DB זמני, scheduler כבוי).

## זרימות קריטיות ופערים
| זרימה | כיסוי קיים | פערים פתוחים |
|---|---|---|
| Pipeline יומי ו-scheduler | orchestrator, settle, retry עם mocks | G4 (catch-up נבדק רק בקונפיגורציה), G5, G6 |
| נעילת pipeline בין תהליכים | asyncio lock בלבד | G3 (`app/pipeline/lock.py` ב-59%) |
| שקלול ההמלצה ותקרת הסיכון | טוב, כולל `test_contracts.py` | G7 (גבולות 70 ו-±15) |
| Compliance gate | פונקציות טהורות ולכל סוכן | G8 (מה ה-API מחזיר; דורש החלטת מוצר על `original_reasoning`) |
| Settlement של תוצאות | טוב (9 + 16 בדיקות) | G2 (upserts על Postgres) |
| Portfolio ledger ו-P/L | domain טוב | G2 (`Numeric(18,6)` לא נבדק על Postgres), G10 (`portfolio.py` ב-64%) |
| Auth ל-API ולדשבורד | 6 routes | G9 (לא כל ה-routes נבדקים) |
| Providers ו-LLM fallbacks | השרשרת נבדקת היטב | G20 |
| Migrations | upgrade/check/downgrade על DB ריק | G12 (אין נתונים; revision מקודד) |
| Watchlist API | חלקי | G11 |
| Worker | חלקי | G21 |

## Gates ואיכות
- **G1:** ב-CI להיכשל כשבדיקות Postgres מדלגות.
- **G15:** להוסיף ל-CI את actionlint, zizmor, hadolint ו-shellcheck.
- **G16:** רצפת coverage לפי חבילה (`pipeline/` ו-`domain/` ב-95%, `llm/` ב-90%), ובדיקה שלכל מודול ב-`app/` יש קובץ בדיקה.
- **G13, G14:** להחליף `sleep` באירועים, להחזיר את `app.state` אחרי כל בדיקה, `pytest-timeout`, וריצה אחת עם `pytest-randomly`.
- **Mutation sampling** (`mutmut`) על `app/domain/scoring.py`, `app/domain/outcomes.py`, `app/pipeline/*`.

## E2E
- **G19:** לנעול ב-env של ה-webServer את `BACKEND_URL` לכתובת שלא מגיעה לשום מקום ואת `BACKEND_API_KEY` לריק, כדי שה-e2e לא יגיע ל-production.
- **G17, G18:** smoke אחד מול ה-stack האמיתי, מצבי שגיאה וריקים, axe, ודפדפן שני לזרימות P0.
- **G22:** preflight לסביבה המקומית (גרסת Python, `npm ci`).

## סדר מוצע
G3, G4, G2, G19, G1, G15, ואחריהם השאר.

## תלויות שדורשות אישור
`pytest-timeout`, `pytest-randomly`, `mutmut`, `@axe-core/playwright` (כולן dev בלבד).

</div>

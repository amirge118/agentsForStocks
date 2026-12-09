<div dir="rtl">

# ספרינט 1: הגנה על הנתונים ו-gate ירוק

הושלם 2026-12-09, חוץ מ-T-21 (עותק גיבוי מחוץ למק).

## מה נעשה

| פריט | מה | PR |
|---|---|---|
| T-20 | `main` מוגן: 3 jobs של CI חובה, בלי push ישיר או force push, גם לאדמין | הגדרת GitHub |
| T-21 | גיבוי יומי ל-DB של production (`pg_dump`, 14 ימים), ושחזור שנבדק מול ספירות השורות | פרופיל `backup` |
| T-1 | auth שנכשל סגור; DB בשם production נדחה מחוץ ל-production; שגיאות לא מדפיסות סודות | #119 |
| T-3, T-4, T-5 | actionlint, hadolint ו-zizmor עוברים; actions נעולים ל-SHA | #120 |
| T-10 | e2e מבודד מה-API של production | #118 |
| T-2 | build מקומי: cache ישן של `.next`; Node 22.23 | — |

## מה אפשר ללמוד

1. **Fail closed:** חסרה קונפיגורציה, המערכת מסרבת לעלות. דרך יציאה מפורשת מותרת, אבל לא ב-production.
2. **Supply chain:** tag אפשר להזיז; SHA לא. לכן נועלים actions ל-SHA ונותנים ל-Dependabot לעדכן.
3. **סודות בהודעות שגיאה:** pydantic מדפיס את הקלט. בדיקה שמגינה מסוד צריכה ערך קצר שלא נחתך, ולהיכשל כשמסירים את ההגנה.
4. **בודקים את מה שבאמת ישמש:** בדיקה לפי שם ה-DB ב-path נעקפה עם `?database=`, כי ה-driver ממזג פרמטרים מעל ה-path.
5. **גיבוי שלא שוחזר הוא תקווה.**
6. **בודקים לפני שמסיקים:** `localhost:5432` היה Postgres מקומי, ו-production על 5433 (`lsof -nP -iTCP:<port> -sTCP:LISTEN`).

## איך לשחק עם זה

```bash
cd ~/Dev/CursorP/agentsForStocks && git checkout main && git pull
# ההגנה על main: הניסיון נדחה, והקומיט הריק מוסר
git commit --allow-empty -m test && git push origin HEAD:main ; git reset --soft HEAD~1
# בדיקות ה-guard של auth; נסה להסיר את hide_input_in_errors ולראות כשל
cd backend && DATABASE_URL=sqlite+aiosqlite:///:memory: .venv/bin/python -m pytest tests/unit/test_config_guards.py -q
# כלי האבטחה של ה-workflow
zizmor --offline .github/workflows && actionlint && hadolint backend/Dockerfile
# דיסק ה-Docker
docker system df
```

</div>

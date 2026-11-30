# יומן שיפורי סוכנים

כל סבב של [לופ השיפור](agent-improvement-loop.md) נרשם כאן, החדש למעלה.

**הסטטוסים:**
- `מתוכנן`: ההשערה נכתבה, ועוד לא רץ כלום.
- `בבדיקה`: ה-eval רץ.
- `נכנס`: השינוי מוזג.
- `נדחה`: ה-eval לא הראה שיפור.
- `נמדד`: יש גם תוצאה מול השוק.

---

## תבנית

```markdown
## <YYYY-MM-DD> · <agent> · <סטטוס>

**מצב (agent_card):** מה הכרטיס הראה. הרמז הראשון, ומספרים רלוונטיים.
**השערה:** מה משנים, ולמה זה אמור לעזור. איזה מדד צריך לזוז.
**שינוי:** קובץ, פרופיל או preset. דבר אחד בלבד.
**בסיס:** `evals/reports/<...>-<agent>-base.json`: דיוק, יציבות, הפרות, fallbacks, טוקנים.
**אחרי:** `evals/reports/<...>-<agent>-<variant>.json`: אותם מדדים.
**החלטה:** נכנס או נדחה, ולמה. קישור ל-PR.
**מול השוק (אחרי 20 ימי מסחר):** אחוז פגיעה ו-alpha לפני ואחרי (`track_report` / `agent_card`).
```

---

## 2026-11-30 · valuation, growth, financial_history, institutional · בבדיקה (קלט ועיבוד)

**מצב:** בדיקה של 13.11 עד 27.11 (`docs/agent-data-sources.md`, עדכון 30.11). ההמלצה הייתה קפואה שבועיים, עם אותו ציון לכל סמל. ‏`valuation` יצא bullish על margin of safety של ‎+188% עד ‎+3153% ‏(OSCR, PGY, EOSE). ל-`growth` חסרו הערכות ב-24 מתוך 27 תוצאות, והוא היה האחרון ב-track record של 5 ימים: 22% פגיעה, alpha ‏‎−6.5%. ‏`financial_history` הציג "0%" כש-CAGR לא חושב, ו-`institutional` ספר מחזיק בלי שינוי מדווח כ-0.

**השערה:** קלט שמונע הטיה ועיבוד בלי אפסים מומצאים ישאירו את הדיוק כמו שהוא, ויורידו את האותות שאין להם בסיס.

**שינוי:** שלושה שינויים, לא אחד. תיקוני באגים בקלט ובעיבוד, לא שינוי של שיפוט:
- `valuation`: מעל ‎+100% התוצאה neutral בלי קריאה למודל.
- `growth`: הערכות מ-Yahoo כשה-FMP מסרב.
- `financial_history` ו-`institutional`: N/A במקום 0.

**בסיס:** `evals/reports/20261130-061856-r4-base.json`.
**אחרי:** `evals/reports/20261130-061335-r4-fixes.json`. שניהם `--repeats 3 --judge`; גם המודל וגם השופט הם Gemini החינמי (`gemini-3.5-flash-lite`), ‏$0.

| מדד | base | אחרי |
|---|---|---|
| Label accuracy | 100% | 100% |
| Stability | 100% | 100% |
| Faithfulness | 96% | 92% |
| Fallbacks / הפרות | 0% / 0% | 0% / 0% |

**מה נמצא:** הירידה בנאמנות היא דגימה אחת: ב-`distressed/financial_history` המודל כתב "persistent negative free cash flow", והשופט סימן את זה כלא נתמך. בתרחיש הזה ה-FCF הוא ‎−1B בכל שנה, כך שהטענה נכונה והשופט טעה. בבסיס הפרומפט הציג שם "FCF: +0.0%", כלומר בדיוק את הבאג. ב-`no_data/valuation` אחת הדגימות עשתה שתי קריאות (מעבר בשרשרת), ולכן יש יותר טוקנים; הפרומפט לא השתנה. מקרי ה-eval לא כוללים סמל קטן בלי הערכות, ולכן את אפקט ה-fallback של `growth` אפשר למדוד רק מול ריצות אמיתיות.

**החלטה:** נכנס. דיוק ויציבות לא השתנו, והירידה בנאמנות היא טעות של השופט.

**מול השוק:** לבדוק אחרי 20 ימי מסחר (מאמצע דצמבר) ב-`track_report --horizon 20` את התפלגות האותות של `growth` ואת עמודת `decisions`.

---

## 2026-11-05 · growth, institutional, valuation · בבדיקה (תקרות ודאות)

**השערה:** ודאות גבוהה על ראיות חלקיות מטה את ההמלצה בלי בסיס. ב-4.11: `growth` בלי `estimates` עד 95%, `institutional` בלי `ownership_trend` עד 85%, `valuation` של PGY על מרווח של 276% ב-90%.

**שינוי:** תקרות בקוד (`confidence_limits`), בלי שינוי בפרומטים:
- `growth` בלי `estimates`: 60%.
- `institutional` בלי `ownership_trend`: 50%.
- `valuation` במרווח מעל 100% או על מלווה או מבטחת: 50%. בלי ערך פנימי: 25%.

**מדידה:**
- הרצה חוזרת של ציוני 4.11 על 9 המניות: אף המלצה לא השתנתה. PGY ירדה מ-+20.5 ל-+10.0 ו-OSCR מ-+26.5 ל-+14.8, ושתיהן נשארות HOLD.
- eval של תרחישים לפני ואחרי (`free_gemini`): דיוק 100% ויציבות 100% בשתי הגרסאות. Gemini החזיר `HTTP 503` בשתיהן, ולכן fallback של 12%–38%. התרחישים לא מגיעים לתקרות, אז ה-eval מראה שאין נסיגה ולא מראה שיפור.

**מול השוק:** עוד אין החלטות שהתבררו. התקרות הן שיקול דעת, ויש לבדוק אותן מול התוצאות הראשונות.

---

## 2026-11-15 · recommendation · התקבל (סבב 3: נתונים לפני פרומט)

**מצב:** מסבב 2. הפרומט של `recommendation` מקבל מכל אנליסט רק אות, ביטחון ומשקל (`_prompt` ב-`app/agents/recommendation.py`), בלי הנימוק. גם `covenant breach` שהאנליסט risk דיווח בתרחיש risk_override לא מגיע למודל. לכן כשמבקשים ממנו לציין סיכון, אין לו סיכון לצטט.

**השערה:** אם הפרומט יכלול שורת נימוק קצרה מכל אנליסט (או לפחות מ-risk ומכל אנליסט שאינו bullish), המודל יצטט סיכון אמיתי והנאמנות תעלה. זה הכלל "נתונים לפני פרומט" מהמדריך.

**שינוי:** קוד, `_prompt` של recommendation: שורת `reasoning` מקוצרת (כ-120 תווים) לכל אנליסט, עם עדכון צילום הפרומט ובדיקה. ההוראה בפרומט נשארת כמו שהיא. הגרסה v3 נשמרת להשוואה נוספת.

**צעדים:**
- eval עם `--repeats 5 --judge`, base מול הקוד החדש.
- מקרה ה-eval של consensus צריך נימוקים ריאליים: כרגע לכל אנליסט יש `"reasoning": "ok"`. לעדכן את `_analysts` ב-`evals/cases.py`, כך שלפחות risk יציין סיכון אמיתי ונמוך (למשל "low leverage; main risk: China supply chain").

**מה בוצע:** הפרומט מקבל בלוק "What each analyst found": הנימוק של כל אנליסט שדיווח, מקוצר ל-200 תווים (`FINDING_CHARS`). ב-13.11 החציון היה 131 תווים, 90% עד 164, והארוך ביותר 209. ההוראה בפרומט לא השתנתה. במקרי ה-eval לכל אנליסט יש עכשיו נימוק ריאלי (`_REASONING` ב-`evals/cases.py`), ו-risk מציין סיכון אמיתי ונמוך.

**תוצאות** (`--repeats 5 --judge`, Gemini חינמי גם כשופט, `gemini-3.5-flash-lite`, $0; הבסיס רץ על אותם מקרים, עם הקוד הקודם):

| מדד | base | אחרי |
|---|---|---|
| Label accuracy | 100% | 100% |
| Stability | 100% | 100% |
| Faithfulness: כולל | 50% | 90% |
| Faithfulness: consensus | 0/5 | 5/5 |
| Faithfulness: risk_override | 5/5 | 4/5 |
| ביטחון ב-consensus | 79% | 79% |
| טוקני קלט | 477 | 634 (+33%) |

דוחות (לא ב-git): `evals/reports/20261115-074303-r3-base.json` ו-`*-r3-findings.json`.

**מה נמצא:** בבסיס המודל המציא סיכון ("macroeconomic headwinds") בכל 5 החזרות של consensus. אחרי השינוי הוא מצטט את הסיכון שהאנליסט דיווח ("China supply chain concentration"), וב-risk_override את הפרטים ("5.2x EBITDA", בדיקה ברבעון הבא). ב-risk_override חזרה אחת מתוך 5 נשפטה לא נאמנה; הדגימה לא נשמרה בדוח (3 דגימות לכל מקרה), אז לא ידוע מה נטען בה.

**החלטה: התקבל.** נאמנות עולה ב-40 נקודות, בלי שינוי בדיוק, ביציבות או בביטחון, תמורת כ-160 טוקני קלט לקריאה. שני מקרים בלבד ושופט מאותו מודל: זה מראה שהמודל מפסיק להמציא סיכון, לא שההמלצות טובות יותר מול השוק. את זה יבדקו התוצאות מתחילת דצמבר.

---

## 2026-11-02 · recommendation · נדחה (סבב 2: `recommendation_v3`)

**מצב:** מסבב 1. ההוראה "for a bullish call, name the main risk too" גרמה להמצאת סיכון בתרחיש consensus.

**השערה:** אם מנסחים את ההוראה מחדש ("name the main risk an analyst reported … if none reported one, say no specific risk was reported"), המודל יפסיק להמציא סיכון.

**שינוי:** `app/llm/prompts/recommendation_v3.md`, שורה אחת. נבחר דרך פרופיל.

**תוצאות** (`--repeats 5 --judge`, gemini חינמי, $0):

| מדד | base | v3 |
|---|---|---|
| Label accuracy | 100% | 100% |
| Stability | 100% | 100% |
| Faithfulness: כולל | 50% | 50% |
| Faithfulness: consensus | 0/5 | 1/5 |
| Faithfulness: risk_override | 5/5 | 4/5 |
| ביטחון ב-consensus | 80% | 90% |
| טוקני קלט | 477 | 519 (+9%) |

דוחות (לא ב-git): `evals/reports/20261102-164600-recommendation-base5.json` ו-`20261102-164810-recommendation-v3.json`.

**מה נמצא:**
- v3 עדיין ממציא סיכון ("market volatility"), ועכשיו גם מייחס אותו לאנליסטים: "The main risk noted by the risk analyst is general market volatility". זה גרוע יותר: המצאה עם מקור מזויף.
- הסיבה: הפרומט מקבל מכל אנליסט רק אות, ביטחון ומשקל, בלי נימוק. אין שום סיכון בקלט, ולכן ניסוח לא יכול לתקן את זה.

**החלטה: נדחה.** אין שיפור בנאמנות, הביטחון עולה ל-90% בלי בסיס, ויש ייחוס מזויף. `recommendation.md` נשאר ברירת המחדל. v3 נשאר בריפו רק כווריאנט להשוואה בסבב 3.

---

## 2026-11-02 · recommendation · נדחה (סבב 1: `recommendation_v2`)

**מצב (`agent_card recommendation --days 30`):**
- 7 ריצות, 0 כישלונות, 0 fallbacks, 0 פערי נתונים, 0 הפרות.
- מודל: gemini.
- עוד אין outcomes.
- יש 2 מקרי eval, שניהם מתויגים.
- הרמז היחיד: "No settled outcomes yet: judge changes with the scenario eval for now".

**השערה:** `recommendation_v2` מנמק טוב יותר (יציבות ונאמנות) בלי לפגוע בדיוק.

**שינוי:** פרופיל `{"recommendation": {"prompt": "recommendation_v2"}}`, בלי שינוי קוד.

**תוצאות** (`--suite scenarios --agents recommendation --repeats 3 --judge`, gemini חינמי, $0):

| מדד | base | v2 |
|---|---|---|
| Label accuracy | 100% | 100% |
| Stability | 100% | 100% |
| Faithfulness (judge) | 17% (1/6) | 33% (2/6) |
| Fallbacks / Violations | 0% / 0% | 0% / 0% |
| ביטחון ב-consensus | 75–85% | 85–90% |
| טוקני קלט בממוצע | 477 | 555 (+16%) |

דוחות (לא ב-git): `evals/reports/20261102-162605-recommendation-base.json` ו-`20261102-162727-recommendation-v2.json`.

**מה נמצא:**
- בתרחיש consensus כל 6 התשובות, בשתי הגרסאות, הוסיפו סיכון שלא הופיע בנתונים, כמו "Main risk remains macroeconomic volatility".
- המקור הוא ההוראה המשותפת לשני הפרומטים: "for a bullish call, name the main risk too".
- בתרחיש risk_override התשובות נאמנות יותר, אבל לפעמים מוסיפות ניסוח כמו "Holding is prudent".

**החלטה: נדחה.**
- ההבדל בנאמנות הוא תשובה אחת מתוך 6, כלומר בגבולות הרעש.
- v2 עולה 16% יותר טוקנים, ונותן ביטחון גבוה יותר בלי בסיס נוסף.
- הבעיה האמיתית משותפת לשתי הגרסאות, ולכן היא עוברת לסבב 2 (למעלה).
- הפרומט הנוכחי נשאר ברירת המחדל.

**מול השוק:** עוד אין החלטות שהתבררו.

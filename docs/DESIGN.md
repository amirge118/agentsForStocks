# Design: the information site

| Field | Value |
|---|---|
| Item | T-35, 2026-12-27 |
| Status | The layout to build from now. Gate 2 stays open: the owner's comments become follow-ups of T-38 |
| Screens | [`design/stock-page.html`](design/stock-page.html): the regular stock page in all seven states. Open it in a browser and pick a state, or add `?state=normal`, `missing`, `unfit`, `differs`, `none`, `fund`, `stale`. Every figure in it is invented |
| Reads with | `docs/PRD.md` (what), `docs/adr/0001-information-site-data.md` (data and API), this file (how it looks) |

A private prototype with real data was the starting point. It stays out of this public repo. Where this file and the prototype differ, this file wins.

## 1. Decisions

1. **Information only.** No amounts, share counts, profit or weights by money, and no mark of which stocks are held. Stock prices, percent moves and company figures are fine.
2. **Every finding is a plain sentence** first; its figure comes second. The sentences come from the API (ADR section 6). The frontend writes no analysis text and applies no threshold.
3. **Colour never carries meaning alone.** Every tone has an icon with its own shape and a word (visible or for screen readers).
4. **Missing is "אין נתון"** with the reason, never 0, a dash or an empty cell.
5. **The call isn't green or red.** קנייה is not a gain. The call shows as a word, an arrow and the English action, in `ink`. Green and red are for measured gains and losses and for tones.
6. **English from a model or a provider is labelled** and set left to right. It is never presented as our explanation.
7. **One language face:** IBM Plex Sans Hebrew replaces Host Grotesk for Hebrew and Latin. Atkinson Hyperlegible Mono stays for figures.
8. **One new colour token,** `control`, because today's control border is too faint (section 6).

**Dropped from the prototype,** because nothing stores them: the hand-written Hebrew summary, the strongest argument for and against, the one-word verdict per question, the "stronger if / weaker if" lists, Hebrew company names, and the "what is normal" line. That last one would also have copied the backend's limits into the frontend. T-37's sentences already say the band in words ("רמה גבוהה").

## 2. Regular stock page

Route: `/symbols/[symbol]`. Built by T-38, with sentences from T-37 and T-39.

### 2.1 Layout

| Region, in DOM order | 1280px | 390px |
|---|---|---|
| Top bar | 48px high, destinations from the right | Same; scrolls inside itself if it has to |
| Name, symbol; price and day change | One row: name at the start (right), price at the end (left) | Two rows |
| View tabs (רגיל, מורחב), then actions: הרצת ניתוח, קריאה כסיפור | One row, 44px targets | Wraps |
| Call panel | Start column, 1.15 parts | Full width |
| Price chart | End column, 1 part | Under the call panel |
| Seven questions | Rows split by a hairline: sentences at the start, figures in a 300px end column | One column: title, sentences, figures, disclosure |

- Container `max-w-6xl`; side padding 16px, 24px from 768px. The two-column layouts start at 1024px. At 768px the page is one column.
- Spacing in 4px steps: 24px above and below each question, 8px between sentences, 20px inside panels.
- Only the call and the chart sit in panels. The questions sit on the page itself: seven more boxes would flatten the hierarchy.
- The call and its reason are visible without scrolling at 1280x800 and 390x844. Measured in the mock: the reason ends at 490px and 676px (762px at 390 with the stale notice). For `model`, the English reasoning may run below.

### 2.2 The header

| Element | Source | Notes |
|---|---|---|
| Company name | `broad_analysis.company_name` | As the provider writes it, in `<bdi dir="ltr">`. Missing, or equal to the symbol: the symbol alone is the `h1` |
| Symbol | Route | `muted`, after the name |
| Price, day change | `market_scanner.metrics.price`, `.change_pct` | Stored values, so only the chart calls a provider on load |
| Call | `recommendation.action` | 40px, weight 600, arrow, then the English word. The page's largest text |
| Score | `recommendation.weighted_score` | One decimal, always signed |
| Score scale | Same, with the ±15 limits | -100 on the left. Two ticks at the limits and a marker; labels -100, -15, +15, +100 |
| Confidence | `recommendation.confidence` | Whole percent |
| Data date | `recommendation.run_date` | `24.12.2026` |
| "למה הקריאה הזאת" | `call` in `/explanations` | For `model`, followed by `recommendation.reasoning` as original English |
| Notices | `needs_review`, `compliance.status` | `Notice` above the call, only when there is one |
| Correctness line | `/outcomes`, 20 sessions, rule of T-32 | "צדקנו ב-2 מתוך 3 קריאות בלתי תלויות (31 שורות יומיות). מעט מדי לאחוז." |
| Disclaimer | `disclaimer` in `/explanations` | Last line of the panel, always |

### 2.3 The seven questions

Each block has, in order: the title (`h2`), all sentences in the order the API gives, any extra content, one to three figures, and the disclosure "מי אמר את זה".

**Figures** repeat values from the `figures` of the sentences, so sentence and figure can't disagree. The first is large (28px), the others 20px. The label is the glossary term in Hebrew with English beside it.

| # | Title | Fields behind the sentences | Figures, first is large | Extra content |
|---|---|---|---|---|
| 1 | מה החברה עושה? | `broad_analysis`: `company_name`, `industry`, `sector`, `market_cap_b` | Market cap; employees (`evidence.employees`) if the API returns it | `broad_analysis.evidence.description`, original English |
| 2 | האם העסק טוב? | `moat`: `avg_gross_margin`, `gross_margin_variance` (swing is its square root). `financial_history.fcf_cagr`. `fundamentals.factors` | Gross margin; free cash flow growth | |
| 3 | האם היא צומחת? | `growth.evidence.revenue_growth`, `financial_history.revenue_cagr`. `earnings`: `beat_rate`, `quarters_analyzed` | Revenue growth; reports above estimates as `3/4` | |
| 4 | האם היא יקרה? | `valuation`: `margin_of_safety`, `avg_intrinsic_value`, `implied_growth`, `growth_rate`, `growth_source`, `cash_flow_dcf_fits`. `fundamentals.factors` (`valuation`) | Margin of safety; growth priced in | Raw figures when the model doesn't fit |
| 5 | מה יכול להשתבש? | `risk`: `debt_to_equity`, `current_ratio`, `beta` | Debt/equity; current ratio; beta | "סוכנים עם סימן שלילי", highest weight first; when none, say so |
| 6 | מה קורה עכשיו? | `technicals.composite`, `sentiment.insider`, `sentiment.news`, `market_scanner.metrics.price_vs_sma20_pct`, `institutional.direction`, `earnings.next_earnings` | Price against the 20-day average; next report | |
| 7 | מה ישנה את דעתנו? | T-39: distance to the nearest limit, analysts that decide alone, days to the report | Distance; days to the report | Latest `outcome_review.lessons[].text`, original English |

**"מי אמר את זה"** is on every question and shows who fed it, by weight. Each row has the Hebrew agent name, its signal in words, confidence, weight and own data date, then its reasoning as original English. An agent that feeds several questions appears under each, with the same row.

| # | Agents, as in the PRD |
|---|---|
| 1 | `broad_analysis` |
| 2 | `financial_history`, `moat`, `fundamentals` |
| 3 | `financial_history`, `growth`, `earnings` |
| 4 | `valuation`, `fundamentals` |
| 5 | `risk`. Agents with a negative signal are in the list above it, not repeated here |
| 6 | `earnings`, `institutional`, `sentiment`, `technicals`, `market_scanner` |
| 7 | `recommendation`, `outcome_review` |

An analyst with weight 0 shows "לא משפיע על הציון" instead of a weight: today `fundamentals`, `technicals`, `sentiment`, `market_scanner` and `outcome_review`. **`recommendation` also has weight 0 but must not get that label:** it is the agent that makes the call. It shows "מסכם את הסוכנים וקובע את הקריאה". Read the weights from `/agents`; only the exception for `recommendation` is by name.

| Agent | Hebrew name | Agent | Hebrew name |
|---|---|---|---|
| `broad_analysis` | סקירת החברה | `risk` | סיכונים |
| `financial_history` | היסטוריה פיננסית | `institutional` | גופים מוסדיים |
| `moat` | יתרון תחרותי | `sentiment` | חדשות ומנהלים |
| `fundamentals` | מדדים פיננסיים | `technicals` | ניתוח טכני |
| `growth` | צמיחה | `market_scanner` | סורק שוק |
| `earnings` | דוחות מול תחזיות | `recommendation` | המלצה |
| `valuation` | הערכת שווי | `outcome_review` | בדיקת תוצאות |

**The card "New since the annual report"** (`FilingNewsCard`, off by default) keeps its place as its own section after the seven questions, since no agent reads it. It is absent when its status is `off`.

### 2.4 States

The mock shows each one at both widths.

| State | When | What changes |
|---|---|---|
| Normal | Code `rule` | As above |
| Missing data | A figure is `null`, or a sentence has tone `no_data` | The sentence says "אין נתון" and why. The figure keeps its label and shows "אין נתון" in the sans face. A failed agent: its question says so in one sentence, and the other six render |
| Valuation doesn't fit | `valuationFit()` is `unfit`, or the reports are in another currency than the market cap (`price.model_unfit` while `valuationFit()` is `no-value`, T-72) | Question 4 says so. The figure reads "המודל לא מתאים". With `unfit`, the raw figures sit in a closed disclosure, without gain/loss colour; for another currency there are none |
| Valuation, weak fit | `weak-fit` | Figures without colour, plus the weak-fit sentence |
| Valuation, no value | `no-value`, unless the reports are in another currency (above) | "אין נתון": no estimate could be calculated. No figure |
| Call differs from the rule | Codes `risk_cap`, `model` | Same place, same weight as a normal reason. `model` adds its English reasoning. Question 7 first says that the model, or the risk cap, decided |
| Too little evidence | Code `thin_evidence` | The reason says so. Question 7 shows no distance |
| No analysis yet | `/explanations` is 404 | Symbol only, no price. An explanation and the page's one amber button, "הרצת ניתוח". The chart stays. No questions |
| Fund | See the contract note below | "לקרן אין קריאה" and why. Only question 6. No name is stored for a fund, so the symbol is the title |
| Stale | `isStale(run_date)`: more than one market day | Notice at the top of the call panel with the date and the days passed. Nothing is dimmed |
| Loading | Pending | Skeletons in the shape of the call panel and the rows; `aria-busy` on the region |
| Load failed | Error | "הטעינה נכשלה", what failed, and "ניסיון חוזר". A failure in the chart doesn't affect the call |

Priority when several hold: load failed, fund, no analysis, then stale together with any other.

**Notes for T-37 and T-38 (read before building):**
- **Zeros that mean "unknown".** The agents store 0 for these when there was nothing to measure. Each must become "אין נתון", never a sentence. "Evidence" below exists only in results stored since T-50.

| Field | 0 is stored when | Would wrongly read as | Telling it from a real 0 |
|---|---|---|---|
| `moat.avg_gross_margin` | No year has a gross margin | "low" | Not certain from `moat` alone. In evidence, `financial_history.evidence.years[].gross_margin` is `null` for every year. Treat exactly 0 as no data always: a five-year average of exactly 0 isn't a real margin |
| `moat.gross_margin_variance` | Fewer than two years have a gross margin | "steady" | Not possible from `moat`, which doesn't store the count. In evidence, count the years with a `gross_margin`: a real 0 needs two or more. Without evidence, treat exactly 0 as no data |
| `earnings.beat_rate`, `avg_surprise_pct` | No reported quarter has an estimate | "rarely beats" | Certain: `quarters_analyzed` is 0 |
| `earnings.avg_1d_return` (extended page) | No report could be matched to prices | "no reaction" | In evidence, `evidence.avg_3d_return_pct` is `null`. Without evidence it can't be told: show "אין נתון" for exactly 0 |
| `technicals.composite` | Under 30 days of prices | "flat" | Certain: `strategies` is `{}`. A real composite of 0 has five strategies |
| `valuation.margin_of_safety` | No market cap, or no intrinsic value | "near our estimate" | Certain: `market_cap` or `avg_intrinsic_value` is 0 or less. New results store `null` once `fix/T-53-negative-ratios` merges; handle both |
| `moat.intangibles_pct` (extended page) | No balance sheet, or the row lacks the field | "no intangibles" | `balance` in `data_gaps` proves the first case only. Otherwise a real 0 can't be told from a missing field: show "אין נתון" for exactly 0 |

  The financial years come from the same provider rows as `moat`, but the two agents can have run on different days. When their data dates differ, use the "without evidence" rule.
- **Text that means "missing".** `broad_analysis.company_name` falls back to the symbol: when it equals the symbol, show the symbol once and no name. `sector` and `industry` fall back to `"Unknown"`, and `earnings.next_earnings` can be `"Unknown"`: all three are "אין נתון", never shown as a value or put in a sentence.
- **Whose growth is it.** When `valuation.growth_source` is `"no revenue history: default"`, `growth_rate` is the model's 4% assumption. Question 4 must not call it the company's own growth or compare the growth priced in with it. Say: "אין היסטוריית הכנסות, ולכן המודל הניח צמיחה של 4.0%."
- **A fund can't be recognised from the API today.** It has no recommendation, like a stock never analysed. Proposal inside the ADR's contract: `/explanations` answers 200 with `call.id = "call.fund"`, and each question that doesn't apply holds one `no_data` sentence with an id starting `fund.`. The page then hides those six and shows the reason once.

## 3. The other pages

Structure for the later cards. **Open** marks what the card must still settle.

**Shared.** The stock page gets tabs when its second view ships: רגיל, מורחב, האם צדקנו. They are links with `aria-current="page"`, not ARIA tabs. The top bar grows the same way: המניות שלי, סקטורים (T-45), האם צדקנו (T-46), סוכנים. Never show a link to a page that doesn't exist yet.

### 3.1 Extended stock page: `/symbols/[symbol]/extended`
1. Same header, without the call panel and chart.
2. **Status filter:** four buttons, each with a count, the status and one line on what it means. One active at a time; pressing it again clears it.
3. The seven questions in the same order, and under each its blocks: two columns from 1024px, one below. Cards in a row share its height, with their last line at the foot, and a card left alone on a row takes the whole row; own heights left holes between the rows. The order never changes.
4. **Data card:** title with English, status tag, one Hebrew line, figures as label and value rows, then the agent and the data date. No signal or confidence: beside a figure they read as a verdict on it ("the company's name, positive, 70%"). **Agent view card** (one per agent): signal, confidence, weight, data gaps, rule violations, and a disclosure with the English reasoning. Violations (`contract_violations`) sit under "חריגות מהכללים" as original English with a count, and are absent when there are none. The add or remove button is at the bottom, by the rules of 3.1.1. A block that gets none has no button, not a disabled one.

| Status | Tag text | Look besides the words |
|---|---|---|
| Shown | קיים ומוצג | `paper-3`, solid `rule-2` border |
| Stored, not shown | שמור ולא מוצג | `cool-soft`, `cool` border |
| Fetched, not stored | נמשך ולא נשמר | `accent-soft`, `accent` border |
| Missing | חסר, with the reason in the card | No fill, dashed border |

- **Evidence tables (T-42):** real tables with a caption or a name. A gap stays a gap. Years run left to right, oldest to newest, in the table as in its chart (section 4). The stored list is newest first, so reverse it.
  - **By year** (income, balance, cash flow, margins; the card takes the full row): one small bar chart per measure in `cool`, a zero line, losses below it, the newest year's figure above. Money measures of a block share a scale; so do the three margins, while return on equity has its own, and the card says so. The last five years, with an empty column for a year no statement covers. The table is in a closed disclosure; its measure names stay in place while the years scroll.
  - **By period** (estimates, quarters): a table, oldest forecast first, newest quarter first.
  - **Lists** (headlines, insider trades, holders, filings, documents): the first three, the rest in a disclosure, ten at most, and the card says the list is not the whole history.
  - **Large figures** read in Hebrew units (מיליון, מיליארד, טריליון).
  - **Currency:** the valuation's evidence names the statement and market currencies (T-72, no value when they differ), but no other stored figure has one and the page shows neither. So a figure from company statements (or derived from them) carries none and the card says "במטבע הדוחות של החברה". Market prices and market value stay in dollars. Insider-trade values have no currency sign: neither source records one.
  - **Not there:** `null` evidence, or a block not collected since its field was added, reads "הנתונים יופיעו אחרי שהסוכן ינתח את המניה מחדש" (a newer run may copy an older result). Stored rows in an unexpected shape say so instead. A collected, empty list reads "אין נתון", or "לא נמצאו" for insider trades. Neither says the company has none of it.
- **Outside links (T-42):** only `http` or `https`, checked again in the frontend; anything else shows as plain text. `target="_blank" rel="noopener noreferrer"`. The host name is visible beside the title (`<bdi dir="ltr">`), taken from the parsed URL and never from the provider's text. The accessible name says that it opens in a new tab.
- **Choosing blocks (T-43):** the button reads "הוסף לדף הרגיל" or "הסר". Moving uses two buttons, "הזזה למעלה" and "הזזה למטה"; dragging is optional and never the only way. A polite live region says what happened; where focus goes is in 3.1.1. "חזרה לברירת המחדל" opens a confirmation dialog. Blocks added to the regular page span the full width under their question. What the page draws is in 3.1.1.
- **Length:** each question is a native disclosure whose summary holds the question (an `h2`) and its count. From 1024px all are open, below it only the first. A link from the list at the top, or a filter that matches inside, opens a question. The choice stays out of the address. The word on screen for a block is "פריט מידע".

#### 3.1.1 Choosing blocks: what the regular page draws (T-43)

One layout serves every stock. Its source is `GET /api/v1/layouts/stock` (the listed block ids, in order). `GET /symbols/{symbol}/inventory` gives each block its `drawing`, its `sentences` (ids from `/explanations`) and its status for one stock. `/explanations` is never filtered by the layout: the page applies it.

**The four forms (`drawing`)**

| `drawing` | What it is | On the regular page | Button |
|---|---|---|---|
| `fixed` | Name (`broad_analysis.name`), price (`market_scanner.price`), call panel (`recommendation.call`), the warning that the valuation model fits badly (`valuation.model_fit`, sentence `price.weak_fit`) | Always, when there is something to draw. Never in the list | None |
| `native` | The page's own form: sentences, the description, the lesson, an agent's row under "מי אמר את זה". These are the default layout | While listed | See below |
| `card` | Not on the default page | While listed: the extended page's block card, under its question | See below |
| `none` | Never stored | Never | None |

**Buttons:** "הסר" on every listed block, whatever its status. "הוסף לדף הרגיל" only on an unlisted `native` or `card` block with status `stored_not_shown`. Adding appends at the end of the list.

**A removed native block** loses its own drawing: all its sentences, in every question (`earnings.next_report` leaves both "what is happening now" and "what would change our mind"); the description; the lesson; or, for `<agent>.view`, that agent's row under every question.

**Never removed:** sentences no block owns (`price.model_unfit`, `*_not_run`, the distance and analyst sentences of "what would change our mind"), the closed raw figures of a valuation that doesn't fit, the English reasoning under a call the model decided, the list of agents with a negative signal, the seven titles, the chart, the correctness line and the filing news.

**Order within a question**
- Listed sentence blocks go in list order. Listed cards come under the sentences, full width, in list order among themselves; in the DOM and on screen they are the question's last part, after "מי אמר את זה".
- A sentence that no listed block of this question owns (no block, a fixed one, or a block of another question) stays next to the sentence it follows in the API's order: right after the nearest earlier block of this question that is still on the page, or first if there is none.
- The description, the lesson and the agent rows have fixed places (agent rows are sorted by weight).
- With the default layout the page looks exactly as it did before T-43.

**Figures column:** a removed block takes its figure with it: the slot is dropped, not filled with "אין נתון". A slot that two blocks feed (revenue growth: `growth.latest_revenue`, and `financial_history.revenue_growth` standing in) stays while either is listed, and goes only when neither is. It shows only the figure of a listed block; when that one has none it says "אין נתון", and never borrows the removed block's.

**A listed card with no data** for this stock is drawn, with its reason. On a fund's page, which has only "מה קורה עכשיו?", that holds for the cards of that question.

**A section** with only cards is still drawn.

**Arranging (regular page):** one button, "סידור הדף", turns arranging on and off (`aria-pressed`). While it is on, each question starts with a list of its listed blocks, each once, under the question the inventory gives it (an agent's row too, although the page draws it under several). The lines are in layout order. The page itself carries no buttons beside its sentences. A line has the block's title and its buttons:
- "הסר" on every line.
- "הזזה למעלה" and "הזזה למטה" on sentence blocks and on cards. A move swaps the block with its neighbour of the same kind in this question, so every press changes the order. At an end the button is disabled. The description, the lesson and the agent rows have fixed places and get no move buttons.
- A block that draws nothing for this stock is in the list too, with the note "לא מציג כלום במניה הזאת".
- "חזרה לברירת המחדל" is beside "סידור הדף" while arranging is on and a layout is saved.

**An unknown layout:** when the saved layout can't be read, or hasn't arrived after 5 seconds, the page draws the default, says so, and offers no way to save.

**After a reset** focus goes to "סידור הדף"; when the new layout can't be read back, to that message. **With a status filter on**, a card just added or removed on the extended page stays in the filtered list until the filter changes, so its button keeps the focus.

**Focus:** it stays on the button pressed while that button is still there: "הוסף" and "הסר" on the extended page are one button whose text changes, and a move button moves with its line. When the button goes, focus goes to "הסר" on the next line, else on the previous one, else to the question's heading; on the extended page, to the block's title. When a move button becomes disabled, focus goes to the opposite one.

**Status `shown`** means the block shows data on the regular page for this stock. A listed card with no data is drawn with its reason and its status stays `missing`. An unlisted block can still be `shown`, and then has no add button: the raw figures of a valuation that doesn't fit, and `recommendation.view` under a call the model decided.

### 3.2 Home: `/`
1. **Run status,** first and only when the last run failed, was partial or is old.
2. `h1` and one sentence: how many calls changed since the previous run. A day without change says so.
3. **What changed:** call before and after, with the reason. Then reports due within 14 days.
4. **The list,** one row per stock: name and symbol, one Hebrew line, call, score, change in call, next report, day change. All of it is stored. At 390px a row stacks in that order. The name's link covers the row; there are no other links in it.
5. **Weak or missing data:** the stocks and what is missing.
- Order: "דורש תשומת לב" (call changed, call differs from the rule, large price move, no usable valuation), with the rule for the order in a disclosure. "לפי סקטור" joins with T-45.
- **Open: the 60-day sparkline** of the prototype. It is out of the row for now: `/symbols/{symbol}/prices` asks the provider, so it would cost a call per stock. The `daily_closes` table holds only what the hidden portfolio pages saved, so it isn't a source for every stock. T-44 can bring it back with a stored series.
- **Open:** the size of a "large" move; the prototype used 5% since the previous run. The one line per stock has no source yet: default, the `call` sentence.

### 3.3 Sectors: `/sectors`, `/sectors/[sector]`
- **List:** each sector is a row with its Hebrew name, count and niches; each niche lists its stocks. Funds and unclassified come last. Below, a table of corrections: company, what the provider says, what we use.
- **Sector page:** niches as a filter, then a comparison table with the questions as rows and companies as columns: tone icon, short text, one figure with its label. The header row and the question column stay visible while scrolling.
- **At 390px** the table turns into a list per question, with one line per company. No sideways scroll.
- **Above the table:** the spread of calls as counts in words ("קנייה 2, החזקה 1, מכירה 0, בלי קריאה 1"), never as a percent; and upcoming reports, nearest first, with company, date and days left. An unknown date is listed last as "אין נתון".
- **Comparing 2 to 4 companies:** `/sectors/compare?symbols=AAPL,JPM`. Checkboxes on the sector page, then "השוואה", which is off below two and says why; after four the remaining boxes are off. The same table and figures as the sector page, with the T-37 sentences in the cells, at any mix of sectors. Each column can be removed. A figure that doesn't fit a company says so in its own cell.
- Medians only from three companies up. A single company is shown alone, and the page says there is nothing to compare it with.
- **Open:** whether four columns stay readable between 768 and 1024px (default: the list form below 1024px), the control for editing a classification (default: a dialog with a sector select and a niche text field), and how "strongest on a question" is computed.

### 3.4 Correctness: `/symbols/[symbol]/correctness`, `/sectors/[sector]/correctness`, `/correctness`
The same page for a stock, a sector and the system. It replaces `/track-record`; the old address redirects to `/correctness`.
1. **How much evidence:** right out of independent calls at 5, 20 and 60 sessions, daily rows, open calls. Counts only below the T-32 minimum, with "מעט מדי לאחוז".
2. **Calls against the index:** diverging bars from zero, per call, with the HOLD band drawn. Bars in `cool`, since a fall is a success after a SELL; "צדקנו" or "טעינו" stands beside each one.
3. **What we said, assumed and got:** a card per call, newest first: call, dates, reason, and three columns for 5, 20 and 60 sessions with stock, index and gap.
4. **Was the reason right:** a two by two table, assumption held or broken against price with us or not: צדקנו מהסיבה שנתנו / הסיבה נכונה, המחיר לא הסכים / היה לנו מזל / טעינו.
5. How right and wrong are decided, in a disclosure. Then every daily row, with the counted ones marked in words.
- **Use T-32's definition of an independent call.** The prototype merged consecutive repeats, which is a different count.
- Outcome words: צדקנו, טעינו, עוד פתוח. Assumptions: התקיימה, לא התקיימה, פתוחה, אי אפשר לבדוק.
- **Open:** ranges and the comparison with holding (T-46).

## 4. Right to left

| Topic | Rule |
|---|---|
| Document | `<html lang="he" dir="rtl">` |
| Spacing, position | Logical utilities only: `ms-` `me-` `ps-` `pe-` `start-` `end-` `text-start` `text-end` `border-s` `rounded-e`. No `ml-`, `pl-`, `left-`, `text-right` outside a `dir="ltr"` box |
| Figures | Each one alone in `<bdi dir="ltr">`: number, sign and unit together (`+2.1%`, `$212.40`, `3/4`, `24.12.2026`). The sign then stays on the left |
| Latin inside Hebrew | Symbols, names and English terms each in `<bdi dir="ltr">`. Punctuation that belongs to the Hebrew sentence stays outside |
| Prefix before a figure | A hyphen outside the `<bdi>`: `ב-<bdi dir="ltr">8.0%</bdi>` |
| Direction marks | Never insert invisible ones, in code, copy or data. `<bdi>` does the job |
| Original English | A block with `lang="en" dir="ltr"`, left aligned, `ink-2`, at most 70 characters wide. Above it, in Hebrew: "מקור באנגלית, מאת המודל" or "מקור באנגלית, מאת ספק הנתונים" |
| Charts | Time and value scales run left to right. Put `direction: ltr` on the SVG itself: inside an RTL page `text-anchor="start"` flips, and axis labels get cut off (seen in the mock). Value axis on the right. Hebrew tooltips keep `dir="rtl"` inside |
| Score scale, signed bars | `dir="ltr"`: negative left, positive right |
| Tables | Text columns align to the start (right). Figure columns align to the end with `tabular-nums`, header included. A table whose columns are periods is `dir="ltr"` with its row labels `dir="rtl"`, so time matches the chart |
| Icons | Mirror only direction of movement (back, next, breadcrumb). Don't mirror check, cross, up, down, or a chart |
| Dates | `24.12.2026`, no month names. A range uses "עד", not a dash |
| Page width | No sideways scroll at 390px. A wide table scrolls in its own focusable, labelled region |

## 5. Typography

| Role | Face | Weights | Use |
|---|---|---|---|
| `font-sans` | IBM Plex Sans Hebrew | 400 text, 500 buttons and labels, 600 headings and the call | Everything a person reads, Hebrew and Latin |
| `font-mono` | Atkinson Hyperlegible Mono | 400, 500 | Figures, dates, ids. Never a label, heading or button |

- **Licence:** both are SIL Open Font License 1.1, checked in the `OFL.txt` of [ibmplexsanshebrew](https://github.com/google/fonts/tree/main/ofl/ibmplexsanshebrew) and [atkinsonhyperlegiblemono](https://github.com/google/fonts/tree/main/ofl/atkinsonhyperlegiblemono). Self-hosting is allowed.
- **`next/font`:** checked in the installed next 16.4.5 (`font-data.json`). `IBM_Plex_Sans_Hebrew` has weights 100 to 700, no variable version, and the subsets `hebrew`, `latin`, `latin-ext`, `cyrillic-ext`. Next also has its fallback metrics, so `adjustFontFallback` can stay on for it.
- **Weight on the wire:** `hebrew` plus `latin` for three weights is about 57 KB (measured from Google Fonts).
- **Why it replaces Host Grotesk:** Host Grotesk has no Hebrew subset, so a Hebrew line would mix two designs. Plex covers both scripts, and two families is our limit.
- **Mono has no Hebrew and no ₪.** Keep Hebrew words and units outside `font-mono`. It has the characters figures need: `+ - % × ±` and the real minus.

```ts
const plex = IBM_Plex_Sans_Hebrew({
  subsets: ["hebrew", "latin"],
  weight: ["400", "500", "600"],
  variable: "--font-plex-hebrew",
  display: "swap",
})
// globals.css: --font-sans: var(--font-plex-hebrew), system-ui, sans-serif;
```

| Step | Size / line height | Use |
|---|---|---|
| `text-xs` | 13px / 1.5 | Metadata, axis labels. The smallest text |
| `text-sm` | 15px / 1.6 | Labels, buttons, tables, original English |
| `text-base` | 16px / 1.6 | Sentences |
| `text-xl` | 20px / 1.25 | Question titles, secondary figures |
| `text-3xl` | 28px / 1.25 | `h1`, first figure, price |
| `text-call` | 40px / 1.1 | The call |

Changes to `globals.css`: set `--text-xs` and `--text-sm` to 13px and 15px (Tailwind's 12px and 14px are small for Hebrew) and `--text-3xl` to 28px, add `--text-call`, set `--tracking-display` to `0` (tight tracking makes Hebrew letters touch), and headings to weight 600 with line height 1.25.

## 6. Colour tokens

All existing tokens stay as they are. One is new:

`--color-control: oklch(54% 0.012 250)`, for the borders of inputs, selects and outline buttons, and for link underlines. **Reason:** `rule-2` on `paper-2` is 2.10:1, and WCAG 1.4.11 asks for 3:1 where a border is what shows a control. `rule` and `rule-2` stay for dividers and panel edges, which are decoration.

Measured by computing the WCAG 2.x ratio from the oklch values rounded to 8-bit sRGB. Text needs 4.5:1, control borders and icons need 3:1.

| Foreground | `paper` | `paper-2` | `paper-3` | Use | Result |
|---|---|---|---|---|---|
| `ink` | 16.53 | 15.32 | 17.37 | Text, the call | Pass |
| `ink-2` | 11.32 | 10.49 | 11.89 | Secondary text, original English | Pass |
| `muted` | 7.42 | 6.88 | 7.80 | Labels, metadata, English terms | Pass |
| `cool` | 9.32 | 8.64 | 9.80 | Chart lines, bars | Pass |
| `ok` | 9.40 | 8.71 | 9.87 | Good icon, gain | Pass |
| `bad` | 6.63 | 6.15 | 6.97 | Bad icon, loss | Pass |
| `accent` | 10.79 | 10.00 | 11.34 | Focus ring, current place | Pass |
| `control` (new) | 3.77 | 3.49 | 3.96 | Control borders, underlines | Pass for controls, never for text |
| `rule-2` | 2.27 | 2.10 | 2.38 | Dividers only | Fails as a control border |
| `rule` | 1.46 | 1.35 | 1.53 | Dividers only | Decoration |

| Pair | Ratio | Result |
|---|---|---|
| `accent-ink` on `accent` (primary button) | 10.68 | Pass |
| `ink` on `accent-soft` / `cool-soft` | 12.33 / 12.12 | Pass |
| `ok` on `ok-soft`, `bad` on `bad-soft` | 7.88, 5.70 | Pass |
| `accent-soft` against `paper-2` (selected segment) | 1.24 | Fill alone isn't enough: add weight 600 and a 2px `accent` underline |
| `ok-soft`, `bad-soft` against `paper-3` (zones of today's `ScoreScale`) | 1.25, 1.22 | Can't be seen. Use ticks and labels at ±15 |

The site has only a dark theme. A light one isn't planned.

## 7. Glossary

Hebrew first, English beside it. T-36 owns the glossary file; this table is its content for the design. The first ten are T-36's required terms.

| Hebrew | English beside it | Meaning, one line |
|---|---|---|
| מרווח ביטחון | margin of safety | כמה השווי שהמודל מעריך גבוה או נמוך ממחיר השוק |
| יתרון תחרותי (חפיר) | moat | מה שמקשה על מתחרים לקחת לחברה לקוחות |
| תזרים מזומנים חופשי | free cash flow | המזומן שנשאר אחרי ההשקעות בעסק |
| ביטא | beta | כמה המניה נוטה לזוז כשהשוק זז |
| יחס שוטף | current ratio | נכסים לטווח קצר מול חובות לטווח קצר |
| חוב להון | debt/equity | כמה חוב יש על כל דולר של הון עצמי |
| אלפא | alpha | הפער בין תשואת המניה לתשואת מדד הייחוס |
| מדד ייחוס | benchmark | המדד שמולו משווים את המניה |
| ביטחון | confidence | כמה הסוכן בטוח בסימן שנתן, מאפס עד מאה |
| צמיחה שנתית ממוצעת | CAGR | קצב הגידול הממוצע בשנה לאורך כמה שנים |
| קנייה | BUY | הציון מעל 15 לפי הכלל |
| החזקה | HOLD | הציון בין שני הספים, כולל הסף עצמו |
| מכירה | SELL | הציון מתחת למינוס 15 לפי הכלל |
| ציון | score | הסימנים של הסוכנים, משוקללים, ממינוס מאה עד מאה |
| משקל | weight | כמה הסוכן משפיע על הציון |
| חיובי, ניטרלי, שלילי | bullish, neutral, bearish | הסימן של סוכן אחד |
| שווי שוק | market cap | המחיר של כל מניות החברה יחד |
| רווח גולמי | gross margin | מה שנשאר מכל מכירה אחרי עלות הייצור |
| צמיחה בהכנסות | revenue growth | השינוי בהכנסות לעומת שנה קודמת |
| דוחות מעל התחזית | beat rate | כמה דוחות עקפו את תחזית האנליסטים |
| שווי מוערך | intrinsic value | השווי שהמודל מחשב לחברה |
| צמיחה שהמחיר מניח | implied growth | הצמיחה שדרושה כדי להצדיק את המחיר |
| ממוצע 20 יום | 20-day average | המחיר הממוצע ב-20 ימי המסחר האחרונים |
| גופים מוסדיים | institutional holders | קרנות וגופים גדולים שמחזיקים במניה |
| קריאה בלתי תלויה | independent call | קריאה שחלון המדידה שלה לא חופף לקודמת |

- Call it **קריאה**, as the PRD does, not "עמדה" or "המלצה". An agent's own output is **סימן**.
- English shows beside a term at its first use in a block, in `muted`. Inside a sentence the Hebrew stands alone.
- The PRD says קריאה בלתי תלויה; keep it over the prototype's "קריאה נפרדת".

## 8. Components

Base: the existing primitives in `components/ui/`. No new dependency. Common to all interactive ones: `:focus-visible` is a 2px `accent` ring at 2px offset and appears at once; hover changes colour only; targets are 44px high on the information pages and never under 24px anywhere; motion is 120 to 220ms on colour, opacity or transform and stops under reduced motion.

| Component | Base | States | Accessibility |
|---|---|---|---|
| `ActionLabel` | Replaces the colours of `ActionBadge` | BUY up, HOLD flat, SELL down; sizes call and row | Icon hidden; the word carries it |
| `ToneSentence` | New | good check, bad cross, neutral equals sign, no_data dashed circle | Icon hidden. Hidden prefix: "לטובה", "לרעה", "ניטרלי", "אין נתון" |
| `Figure` | From `metric.tsx` | Large, normal, missing | `dl` / `dt` / `dd`. Missing is text, not a dash |
| `ScoreScale` | Exists | Value, outside the limits | `role="meter"` with a Hebrew `aria-valuetext`; labels hidden from readers |
| `QuestionSection` | New | Loaded, partial, failed, loading | `section` named by its `h2` |
| `AgentDisclosure` | Native `details` | Closed (default), open | Enter and Space work natively. 44px summary with underline and chevron. Never put a control inside the summary |
| `OriginalText` | New | Model, provider, missing | `lang="en" dir="ltr"`, Hebrew label. Plain text only |
| `Notice` | New | Stale, needs review, valuation, run failed | Text with an icon. No `alert` role for what was there at load |
| `Term` | New, reads the glossary | Hebrew with or without English | English in `<bdi lang="en" dir="ltr">`. Never hide a meaning in hover only; long meanings go in a disclosure |
| `Button` | Exists; add a 44px size | Default, outline (`control` border), hover, active, disabled, busy | Busy keeps its label and width and sets `aria-busy`. One amber button per page at most |
| `RunPipelineButton` | Exists | Idle, running, started, already running (409), failed | Result in a live region or toast, in Hebrew |
| `PriceChart` | Exists | Range pressed, loading, failed, empty | `role="img"` with a label giving first and last value; the prices as a table in a disclosure |
| `Segmented` | From the range and horizon pickers | Selected, hover, disabled with the reason in the label | `role="group"`, `aria-pressed`. Selected: weight 600, fill and underline |
| `ViewTabs`, `MainNav` | Links | Current, hover | `nav` with a label, `aria-current="page"`. A skip link comes before the top bar |
| `StatusTag` | `Badge` | The four statuses of 3.1 | Status in words |
| `StockRow` | New (T-44) | Changed, unchanged, no analysis | One link per row; the focus ring goes around the row |
| `ConfirmDialog` | Native `dialog` | Open, busy, failed | Focus starts on cancel and returns to the opener; Escape closes |

Checked in the mock: seven states at 1280 and 390px, closed and open disclosures, no sideways overflow, no target under 24px in either direction (the demo bar at the top of the mock is not part of the design and is left out), and no axe violation for the WCAG 2.0 to 2.2 A and AA rules. The app still needs its own check, since the mock isn't its code. A keyboard and screen-reader pass was not done.

## 9. Where each card builds from

| Card | Sections | Watch for |
|---|---|---|
| T-36 Hebrew shell | 4, 5, 6 (`control`), 7; `MainNav`, `Term`, `OriginalText`, `Button` in 8 | Update the font and token notes in `CLAUDE.md`. If it merges without the text sizes or `control`, T-38 adds them |
| T-37 Hebrew sentences | 2.3, 2.4 (notes), 7 | Zeros and texts that mean unknown; whose growth it is; the fund answer |
| T-38 Regular page | 2, 8, the mock | Figures come from the API's `figures` |
| T-39 What would change our mind | 2.3 question 7, 2.4 (differs, too little evidence) | Exactly ±15 is HOLD |
| T-40 Inventory | 3.1 statuses, 2.3 agent names | |
| T-41 Extended page | 3.1, 8 | Cards in a row share its height |
| T-42 Evidence | 3.1, 4 (charts, tables) | Gaps, not zeros; the link rules |
| T-43 Choosing blocks | 3.1, 3.1.1, `ConfirmDialog` | Works by keyboard; the buttons follow 3.1.1 |
| T-44 Home | 3.2, `StockRow` | No sign of what is held |
| T-45 Sectors | 3.3 | Counts, not percents; no sideways scroll at 390px |
| T-46 Correctness | 3.4 | T-32's counting rule |

Suggestions outside the PRD, for the product manager: a stored Hebrew company name; one summary line per stock from code; strongest argument for and against, chosen by the largest contributions.

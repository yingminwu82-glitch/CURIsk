# Agent 6 — Workspace Language Switching (English / 繁體中文 / 简体中文)

Agent 6 has its own, self-contained i18n layer under `frontend/src/agents/agent6/i18n/`. It is independent from Agent 5's i18n (different provider, different storage key, different dictionaries) and does not change any backend API, database schema, Pydantic schema, alert/impact rules, lifecycle, dashboard statistics or API enum values.

## Files

| File | Purpose |
|---|---|
| `frontend/src/agents/agent6/i18n/types.ts` | `A6Language = 'en' \| 'zh-TW' \| 'zh-CN'`, language option list (`English`, `繁體中文`, `简体中文`), `A6Translate` type |
| `frontend/src/agents/agent6/i18n/index.ts` | `A6LanguageProvider`, `useA6Translation`, `useA6()` (`language`, `setLanguage`, `t`, `e`, `td`, `basis`), `A6_LANGUAGE_STORAGE_KEY = 'curisk_agent6_language'`, `normalizeA6Language` (invalid values fall back to `en`) |
| `frontend/src/agents/agent6/i18n/translations.ts` | key lookup (`translateKey`), `{placeholder}` interpolation, enum display (`translateEnum`), basis formatting (`formatBasisCode`), static/dynamic backend text handling |
| `frontend/src/agents/agent6/i18n/zh-CN.ts` | 简体中文 dictionary (871 entries: UI keys, `enum.*` codes, backend static text, dynamic label maps) |
| `frontend/src/agents/agent6/i18n/zh-TW.ts` | 繁體中文 dictionary (same key set) |
| `frontend/src/agents/agent6/i18n/serverPatterns.ts` | Pattern-based Chinese rendering of backend-generated sentences that embed ids/numbers (impact summary, finding rationales, alert titles/summaries/trigger subjects, early-warning signal details, action titles/rationales, lifecycle notes) |
| `frontend/src/agents/agent6/components/LanguageSwitcher.tsx` | Header language dropdown (button + listbox, active state check icon, closes on outside click / Escape) |
| `frontend/src/agents/agent6/agent6-i18n.css` | Switcher styling + Chinese layout tweaks (letter-spacing, wrapping, 390 px top-bar constraints). Scoped to the Agent 6 workspace only; `frontend/src/index.css` is not modified |
| `frontend/src/agents/agent6/shared.tsx` | Shared chips (`LevelChip`, `StatusChip`, `PriorityChip`, `DataNatureChip`, `RefBadge`) now render translated enum labels; date/time/hours formatters accept the active language |
| `frontend/src/agents/agent6/Agent6Workspace.tsx` | Wraps the workspace in `A6LanguageProvider`, adds `data-lang` to the shell and mounts `LanguageSwitcher` in the top bar next to the company selector / Refresh button |
| `frontend/src/agents/agent6/types/agent6.ts` | Added `A6AlertCaseSummary` for the subset of case fields returned inside the alert-detail payload (type-only change; API contract unchanged) |

All seven module pages (`RelationshipExposurePage`, `ImpactAssessmentPage`, `ScenarioAnalysisPage`, `PrioritisationPage`, `ActionsPage`, `CasesPage`, `DashboardPage`) and `AlertDetailDrawer` consume the shared `useA6()` hook.

## Behaviour

- **Location:** Agent 6 top bar (`.a6-topbar-actions`), between the company selector and the Refresh button; works on desktop and 390 px mobile.
- **Options:** `English`, `繁體中文`, `简体中文` (in that order). The active option has an `active` class and check icon.
- **Instant switch:** clicking an option updates the shared React context — no reload, no navigation; the current module, selected company, filters/search text, open case detail and loaded data are preserved.
- **Persistence:** `localStorage['curisk_agent6_language']` (values `en` / `zh-TW` / `zh-CN`); restored when re-entering Agent 6 and after refresh; invalid/missing values fall back to English. Agent 5's `curisk.agent5.language` is never read or written by Agent 6.
- **API values stay raw:** sorting, filtering and API submissions keep raw values (`CRITICAL`, `HIGH`, `INVESTIGATION_IN_PROGRESS`, `P1`, …). Only display text is mapped through `e(code)` / `t(key)`.
- **Not translated by design:** company names, entity ids, source names, URLs, user-entered notes/free text and raw data values (e.g. event-type identifiers inside evidence notes) are shown as recorded.

## Coverage

Translated across all seven modules: sidebar module names/descriptions, entity card, top bar & breadcrumbs, page titles/descriptions, KPI cards, section titles/descriptions, table headers, form labels/placeholders/help text, buttons, filters, empty states, notices, validation/success/error messages from the frontend, confirmation dialogs, `title`/`aria-label` tooltips, alert detail drawer, case detail, data-layer / basis explanations, status/severity/priority/urgency/outcome chips, hook states, and static backend texts (rule names/descriptions, standard assumptions, autonomy/independence notes, default checklist, data-gap / completeness / dashboard basis texts).

Dynamic backend sentences with embedded ids/numbers are rendered in Chinese through pattern translation (impact summary, 8 finding rationales, alert titles/summaries/trigger subjects, early-warning signal details, action titles/descriptions/rationales, `Investigation:` case titles, lifecycle notes such as "Investigation case … created." and "Alert created by rule '…'"). Sentences that do not match a known template fall back to the original backend English text (data), e.g. unusual missing-data finding rationales, some formula-like priority-breakdown basis strings (`impact_level=CRITICAL`), and raw evidence notes.

There are no chart components in Agent 6 (dashboards and scenario results are tables/KPIs), so no chart titles/legends/tooltips require translation.

## Verification

| Check | Result |
|---|---|
| `npx tsc --noEmit -p tsconfig.json` | clean |
| `npm run build` | built successfully |
| `p16_agent6_i18n_test.py` (new Playwright suite: switching, persistence, Agent 5 isolation, invalid fallback, zh-CN full flow across modules 01–07, zh-TW spot-checks, English restore, 390 px responsive zh-CN, API raw values, console/HTTP errors) | **78/78 checks passed** |
| `p15_agent6_test.py` (existing English end-to-end regression) | **115/115 checks passed** |

Screenshots (`C:\Users\yingm\AppData\Local\Temp\agent5_audit\`): `a6_i18n_zh_cn_relationship.png`, `a6_i18n_zh_cn_impact.png`, `a6_i18n_zh_cn_scenarios.png`, `a6_i18n_zh_cn_drawer.png`, `a6_i18n_zh_cn_actions.png`, `a6_i18n_zh_cn_cases.png`, `a6_i18n_zh_cn_dashboard.png`, `a6_i18n_zh_cn_dashboard_mobile.png`, `a6_i18n_zh_tw_dashboard.png`.

## Known limitations

- Backend error messages (`detail` strings returned by FastAPI, e.g. duplicate-evidence 409 or malformed input 422) are displayed as returned by the API (English); frontend-side validation and success messages are translated.
- Free-text analytical sentences generated by the backend that do not match a translation pattern remain in English (source data from the API); the backend was intentionally not modified.
- Priority-breakdown "basis" strings show raw formula identifiers (e.g. `impact_level=CRITICAL`, `exposure_at_risk 4750000.0 / (2 × threshold 2000000) = 100`).
- Evidence notes tied to raw event types (e.g. `lawsuit · dimension legal_regulatory_risk`) keep their recorded identifiers.

# Persian evaluation harness

`tests/evals/` measures **answer/retrieval quality**, complementing the unit/integration tests
that check code correctness. It is intentionally not part of the default test run or CI (the
live tier costs money and needs a database).

## Tiers

1. **Offline (always runs, free, no network/DB)** — deterministic checks on realistic Persian
   customer utterances:
   - `price_filter`: budget/price extraction (magnitudes, Persian digits, word numbers, glued
     currency words like «۳۰۰تومان», per-meter prices, size/model ranges that must not look
     like prices). 25 cases.
   - `category_filter`: category detection incl. ZWNJ/spacing variants («لپ‌تاپ» vs «لپ تاپ»).
   - `intent_parse`: defensive parsing of the intent classifier's JSON (code fences, malformed
     text, invalid literals, partial objects).
2. **Live (opt-in; costs real LLM/embedding calls)** — on a synthetic shop in a dedicated
   database (`EVAL_DATABASE_URL`):
   - `retrieval`: 9 queries through `CatalogService.search` over 12 products; reports
     hit@1, hit@3 and MRR.
   - `reply`: 6 real multi-turn scenarios through the orchestrator (pinned-product price
     question, budget search, multi-turn budget constraint, FAQ/warranty, out-of-catalog
     product, price objection). Each reply gets cheap deterministic assertions
     (`must_include_any` / `must_not_include`) **and** an LLM judge grade with a rubric.

## Running

```powershell
# Offline only
.venv\Scripts\python.exe tests\evals\run_evals.py

# Offline + live (dedicated DB; name must contain "eval" or end with "_test")
$env:RUN_EVALS = "1"
$env:EVAL_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/sales_assistant_eval_test"
.venv\Scripts\python.exe tests\evals\run_evals.py --live
```

- The live tier creates/migrates the database, rebuilds the `eval-shop` fixture, and always uses
  Redis DB 15 for rate-limit/state keys. LLM/embedding settings come from `.env`
  (`OPENAI_API_KEY`, `OPENAI_BASE_URL`, models, prices, etc.).
- Exit code is `0` only if every executed suite passes.
- Reports are written to `reports/evals/` (gitignored): `eval-<timestamp>.json`,
  `eval-<timestamp>.csv` and `latest.json`. The live report also includes the total Toman model
  cost of the eval-shop runs (`shop_cost_toman`).

## Adding cases

Append to `tests/evals/cases.py`:

- price/category/intent cases → tuples/dicts in `PRICE_FILTER_CASES`,
  `CATEGORY_FILTER_CASES`, `INTENT_PARSE_CASES`.
- retrieval → `{"query": "...", "expected_any": ["substring", ...]}`.
- reply → `{"name", "messages", "product_title"?, "must_include_any", "must_not_include",
  "rubric"}`.

Keep the live fixture small (it is meant as a fast smoke eval, not a full benchmark); for deeper
benchmarks extend `EVAL_PRODUCTS` / `REPLY_SCENARIOS` locally or in a separate dataset module.

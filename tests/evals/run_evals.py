#!/usr/bin/env python
"""Persian evaluation harness for the sales assistant.

Offline evals (always run, free, no network/DB): price/category extraction and defensive intent
JSON parsing on realistic customer utterances.

Live evals (opt-in; cost real LLM/embedding calls): builds a small synthetic shop in a
*dedicated* database, runs retrieval queries and real multi-turn conversations through the
orchestrator, checks cheap deterministic assertions and grades each reply with an LLM judge.
They never run as part of the default test suite / CI.

Usage (PowerShell, from the project root):

    # offline only
    .venv\\Scripts\\python.exe tests\\evals\\run_evals.py

    # offline + live (needs RUN_EVALS=1 and a dedicated eval/test database)
    $env:RUN_EVALS = "1"
    $env:EVAL_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/sales_assistant_eval_test"
    .venv\\Scripts\\python.exe tests\\evals\\run_evals.py --live

Reports are written to reports/evals/ (gitignored): a timestamped JSON, latest.json and a CSV
summary. Exit code is 0 only when every executed suite passed.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[1]
for _path in (str(PROJECT_ROOT), str(HERE)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from cases import (  # noqa: E402
    CATEGORY_FILTER_CASES,
    EVAL_FAQS,
    EVAL_PRODUCTS,
    EVAL_SHOP,
    INTENT_PARSE_CASES,
    PRICE_FILTER_CASES,
    REPLY_SCENARIOS,
    RETRIEVAL_CASES,
)

EVAL_SLUG = "eval-shop"

JUDGE_PROMPT = """تو داور کیفیت پاسخ یک دستیار فروش فارسی‌زبان هستی.
معیار ارزیابی (rubric):
{rubric}

گفتگوی مشتری با دستیار:
{transcript}

پاسخ نهایی دستیار:
{reply}

فقط یک JSON معتبر و بدون توضیح اضافه برگردان، دقیقاً با این کلیدها:
{{"pass": true یا false, "reason": "دلیل کوتاه فارسی"}}
اگر پاسخ دستیار با معیار ارزیابی مطابقت دارد pass را true بگذار، وگرنه false."""


# ── Offline evals ───────────────────────────────────────────────────────────────────────────


def run_offline_evals() -> dict:
    from app.orchestrator.intents import (
        extract_category_filter,
        extract_price_filter,
        parse_analyze_intent_response,
    )

    failures: list[dict] = []

    price_passed = 0
    for text, expected in PRICE_FILTER_CASES:
        got = extract_price_filter(text)
        if got == expected:
            price_passed += 1
        else:
            failures.append(
                {"suite": "price_filter", "case": text, "expected": expected, "got": got}
            )

    category_passed = 0
    for text, categories, expected in CATEGORY_FILTER_CASES:
        got = extract_category_filter(text, categories)
        if got == expected:
            category_passed += 1
        else:
            failures.append(
                {
                    "suite": "category_filter",
                    "case": text,
                    "expected": expected,
                    "got": got,
                }
            )

    intent_passed = 0
    for case in INTENT_PARSE_CASES:
        got = parse_analyze_intent_response(
            case["raw"],
            fallback_mode=case["fallback_mode"],
            fallback_stage=case["fallback_stage"],
        )
        if got == case["expected"]:
            intent_passed += 1
        else:
            failures.append(
                {
                    "suite": "intent_parse",
                    "case": case["name"],
                    "expected": case["expected"],
                    "got": got,
                }
            )

    suites = {
        "price_filter": {"passed": price_passed, "total": len(PRICE_FILTER_CASES)},
        "category_filter": {"passed": category_passed, "total": len(CATEGORY_FILTER_CASES)},
        "intent_parse": {"passed": intent_passed, "total": len(INTENT_PARSE_CASES)},
    }
    total = sum(item["total"] for item in suites.values())
    passed = sum(item["passed"] for item in suites.values())
    return {
        "passed": passed,
        "total": total,
        "accuracy": round(passed / total, 4) if total else 0.0,
        "suites": suites,
        "failures": failures,
    }


# ── Live evals ──────────────────────────────────────────────────────────────────────────────


def _parse_judge_json(raw: str) -> tuple[bool | None, str]:
    cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end <= start:
        return None, "no JSON object in judge output"
    try:
        data = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        return None, f"invalid judge JSON: {exc}"
    passed = data.get("pass")
    if not isinstance(passed, bool):
        return None, "judge JSON is missing a boolean 'pass'"
    return passed, str(data.get("reason") or "")


def _ensure_database(eval_db_url: str) -> None:
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    url = make_url(eval_db_url)
    admin_engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": url.database},
            ).scalar()
            if not exists:
                safe = (url.database or "").replace('"', '""')
                conn.execute(text(f'CREATE DATABASE "{safe}"'))
    finally:
        admin_engine.dispose()


def _migrate() -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    command.upgrade(config, "head")


def _reset_and_seed_eval_shop(session) -> object:
    from sqlalchemy import delete, select, update

    from app.ai.embeddings import embed_text
    from app.db.models import (
        ChannelIdentity,
        Conversation,
        EndUser,
        Event,
        Faq,
        Message,
        Product,
        Shop,
        ShopChannel,
        UsageRecord,
    )

    shop = session.scalar(select(Shop).where(Shop.slug == EVAL_SLUG))
    if shop is not None:
        shop_id = shop.id
        conv_ids = select(Conversation.id).where(Conversation.shop_id == shop_id)
        session.execute(
            update(ChannelIdentity)
            .where(ChannelIdentity.shop_id == shop_id)
            .values(active_conversation_id=None)
        )
        session.execute(delete(UsageRecord).where(UsageRecord.shop_id == shop_id))
        session.execute(delete(Event).where(Event.shop_id == shop_id))
        session.execute(delete(Message).where(Message.conversation_id.in_(conv_ids)))
        session.execute(delete(Conversation).where(Conversation.shop_id == shop_id))
        session.execute(delete(ChannelIdentity).where(ChannelIdentity.shop_id == shop_id))
        session.execute(delete(EndUser).where(EndUser.id.notin_(select(ChannelIdentity.end_user_id))))
        session.execute(delete(ShopChannel).where(ShopChannel.shop_id == shop_id))
        session.execute(delete(Faq).where(Faq.shop_id == shop_id))
        session.execute(delete(Product).where(Product.shop_id == shop_id))
        session.delete(shop)
        session.commit()

    shop = Shop(
        slug=EVAL_SLUG,
        name=EVAL_SHOP["name"],
        welcome_message=EVAL_SHOP["welcome_message"],
        description=EVAL_SHOP["description"],
        categories=EVAL_SHOP["categories"],
        support_info=EVAL_SHOP["support_info"],
        tone_style=EVAL_SHOP["tone_style"],
        plan="pro",
    )
    session.add(shop)
    session.flush()
    for item in EVAL_PRODUCTS:
        session.add(
            Product(
                shop_id=shop.id,
                slug=item["slug"],
                title=item["title"],
                category=item["category"],
                description=item["description"],
                price=item["price"],
                purchase_url=item["purchase_url"],
                tags=item.get("tags", []),
                stock=10,
                embedding=embed_text(f"{item['title']}\n{item['description']}"),
            )
        )
        session.flush()
    for faq in EVAL_FAQS:
        session.add(
            Faq(
                shop_id=shop.id,
                question=faq["question"],
                answer=faq["answer"],
                embedding=embed_text(f"{faq['question']}\n{faq['answer']}"),
            )
        )
    session.commit()
    return shop


def _run_retrieval_eval(session, shop) -> dict:
    from app.core.catalog import CatalogService

    cases = []
    hit1 = hit3 = 0
    reciprocal_ranks: list[float] = []
    for case in RETRIEVAL_CASES:
        products = CatalogService.search(session, shop.id, case["query"], top_k=3)
        titles = [product.title for product in products]
        rank = None
        for position, title in enumerate(titles, start=1):
            if any(expected in title for expected in case["expected_any"]):
                rank = position
                break
        if rank == 1:
            hit1 += 1
        if rank is not None and rank <= 3:
            hit3 += 1
        reciprocal_ranks.append(1.0 / rank if rank else 0.0)
        cases.append(
            {
                "query": case["query"],
                "expected_any": case["expected_any"],
                "rank": rank,
                "titles": titles,
                "passed": rank is not None and rank <= 3,
            }
        )
    total = len(RETRIEVAL_CASES)
    return {
        "total": total,
        "hit_at_1": round(hit1 / total, 4) if total else 0.0,
        "hit_at_3": round(hit3 / total, 4) if total else 0.0,
        "mrr": round(sum(reciprocal_ranks) / total, 4) if total else 0.0,
        "passed": hit3 == total,
        "cases": cases,
    }


def _run_reply_eval(session, shop) -> dict:
    from sqlalchemy import select

    from app.ai.llm import complete
    from app.core.chat import ChatService
    from app.db.models import ChannelType, Conversation, Product

    scenarios = []
    for scenario in REPLY_SCENARIOS:
        visitor = f"eval:{scenario['name']}:{uuid.uuid4().hex[:8]}"
        identity = ChatService.get_or_create_identity(
            session, shop, ChannelType.web, visitor, display_name=f"eval-{scenario['name']}"
        )
        product = None
        if scenario.get("product_title"):
            product = session.scalar(
                select(Product).where(
                    Product.shop_id == shop.id, Product.title == scenario["product_title"]
                )
            )
        start_turn = ChatService.start(session, identity, shop, product)
        conversation = session.get(Conversation, start_turn.conversation_id)
        replies: list[str] = []
        for message in scenario["messages"]:
            turn = ChatService.send(session, conversation, shop, message)
            replies.append(turn.text)
        final_reply = replies[-1] if replies else ""
        lowered = final_reply.lower()

        deterministic_ok = True
        notes: list[str] = []
        must_include_any = scenario.get("must_include_any") or []
        if must_include_any and not any(term.lower() in lowered for term in must_include_any):
            deterministic_ok = False
            notes.append(f"missing any of {must_include_any}")
        must_not_include = scenario.get("must_not_include") or []
        forbidden = [term for term in must_not_include if term.lower() in lowered]
        if forbidden:
            deterministic_ok = False
            notes.append(f"contains forbidden terms {forbidden}")

        transcript_lines: list[str] = []
        for index, message in enumerate(scenario["messages"]):
            transcript_lines.append(f"مشتری: {message}")
            if index < len(replies):
                transcript_lines.append(f"دستیار: {replies[index]}")
        transcript = "\n".join(transcript_lines)

        judge_pass: bool | None = None
        judge_reason = ""
        try:
            raw_verdict = complete(
                JUDGE_PROMPT.format(rubric=scenario["rubric"], transcript=transcript, reply=final_reply),
                [],
                "حالا حکم بده.",
                temperature=0,
                max_tokens=200,
            )
            judge_pass, judge_reason = _parse_judge_json(raw_verdict)
        except Exception as exc:  # judge outage is reported, never silently skipped
            judge_reason = f"judge call failed: {exc}"

        scenarios.append(
            {
                "name": scenario["name"],
                "messages": scenario["messages"],
                "final_reply": final_reply,
                "deterministic_ok": deterministic_ok,
                "deterministic_notes": notes,
                "judge_pass": judge_pass,
                "judge_reason": judge_reason,
                "passed": deterministic_ok and judge_pass is True,
            }
        )
    passed = sum(1 for item in scenarios if item["passed"])
    return {
        "passed": passed,
        "total": len(scenarios),
        "all_passed": passed == len(scenarios),
        "scenarios": scenarios,
    }


def run_live_evals() -> dict:
    """Runs retrieval + real-reply evals against a dedicated eval database. Requires
    EVAL_DATABASE_URL (name must contain 'eval' or end with 'test'/'-test') and a working LLM /
    embedding provider in .env or the environment; costs real API calls."""
    eval_db_url = os.environ.get("EVAL_DATABASE_URL", "").strip()
    if not eval_db_url:
        raise RuntimeError(
            "EVAL_DATABASE_URL is required for live evals "
            "(a dedicated database whose name contains 'eval' or ends with '_test')"
        )
    from urllib.parse import urlsplit, urlunsplit

    from sqlalchemy.engine import make_url

    db_name = make_url(eval_db_url).database or ""
    if not (db_name == "test" or db_name.endswith("_test") or db_name.endswith("-test") or "eval" in db_name):
        raise RuntimeError(
            f"refusing to run live evals against database {db_name!r}: "
            "use a dedicated eval/test database"
        )
    # Must be set before any app.db / app.config import (settings are read at import time).
    os.environ["DATABASE_URL"] = eval_db_url
    # Use the dedicated Redis database so eval traffic never mixes with development caches.
    parts = urlsplit(os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
    os.environ["REDIS_URL"] = urlunsplit(parts._replace(path="/15"))

    _ensure_database(eval_db_url)
    _migrate()

    from sqlalchemy import func, select

    from app.db.base import SessionLocal
    from app.db.models import UsageRecord

    with SessionLocal() as session:
        shop = _reset_and_seed_eval_shop(session)
        retrieval = _run_retrieval_eval(session, shop)
        reply = _run_reply_eval(session, shop)
        cost_toman = session.scalar(
            select(func.coalesce(func.sum(UsageRecord.cost_toman), 0)).where(
                UsageRecord.shop_id == shop.id
            )
        )
    return {
        "retrieval": retrieval,
        "reply": reply,
        "shop_cost_toman": float(cost_toman or 0),
    }


# ── Reporting ───────────────────────────────────────────────────────────────────────────────


def _write_report(report: dict) -> Path:
    out_dir = PROJECT_ROOT / "reports" / "evals"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    json_path = out_dir / f"eval-{stamp}.json"
    json_path.write_text(payload, encoding="utf-8")
    (out_dir / "latest.json").write_text(payload, encoding="utf-8")

    rows: list[dict] = []
    for failure in report.get("offline", {}).get("failures", []):
        rows.append(
            {
                "suite": f"offline:{failure['suite']}",
                "case": str(failure.get("case", "")),
                "passed": False,
                "detail": f"expected={failure.get('expected')!r} got={failure.get('got')!r}",
            }
        )
    live = report.get("live") or {}
    for case in (live.get("retrieval") or {}).get("cases", []):
        rows.append(
            {
                "suite": "live:retrieval",
                "case": case["query"],
                "passed": case["passed"],
                "detail": f"rank={case['rank']} titles={' | '.join(case['titles'])}",
            }
        )
    for scenario in (live.get("reply") or {}).get("scenarios", []):
        detail = f"judge={scenario['judge_pass']} reason={scenario['judge_reason']}"
        if scenario["deterministic_notes"]:
            detail += " notes=" + "; ".join(scenario["deterministic_notes"])
        rows.append(
            {
                "suite": "live:reply",
                "case": scenario["name"],
                "passed": scenario["passed"],
                "detail": detail,
            }
        )
    csv_path = out_dir / f"eval-{stamp}.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=["suite", "case", "passed", "detail"])
        writer.writeheader()
        writer.writerows(rows)
    return json_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Persian evaluation harness for the sales assistant")
    parser.add_argument(
        "--live",
        action="store_true",
        help="also run live retrieval/reply evals (requires RUN_EVALS=1 and EVAL_DATABASE_URL)",
    )
    parser.add_argument("--no-report", action="store_true", help="do not write files under reports/")
    args = parser.parse_args(argv)

    try:
        from dotenv import load_dotenv

        load_dotenv(PROJECT_ROOT / ".env")
    except Exception:
        pass

    report: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "offline": run_offline_evals(),
    }
    offline = report["offline"]
    ok = offline["passed"] == offline["total"]
    print(
        f"[offline] {offline['passed']}/{offline['total']} passed "
        f"(accuracy {offline['accuracy'] * 100:.1f}%)"
    )
    for name, suite in offline["suites"].items():
        print(f"  - {name}: {suite['passed']}/{suite['total']}")
    for failure in offline["failures"]:
        print(f"  FAIL {failure['suite']}: {failure['case']!r} -> {failure['got']!r} (expected {failure['expected']!r})")

    live_requested = args.live or os.environ.get("RUN_EVALS") == "1"
    if live_requested:
        if os.environ.get("RUN_EVALS") != "1":
            print("[live] skipped: set RUN_EVALS=1 to allow real LLM/embedding calls")
        else:
            live = None
            try:
                live = run_live_evals()
            except Exception as exc:  # invalid API key, unreachable DB, ... -> report, never hide
                report["live_error"] = f"{type(exc).__name__}: {exc}"
                print(f"[live] FAILED: {report['live_error']}")
                ok = False
            if live is not None:
                report["live"] = live
                retrieval = live["retrieval"]
                reply = live["reply"]
                print(
                    f"[live:retrieval] hit@1={retrieval['hit_at_1'] * 100:.1f}% "
                    f"hit@3={retrieval['hit_at_3'] * 100:.1f}% mrr={retrieval['mrr']:.3f} "
                    f"({retrieval['total']} queries)"
                )
                for case in retrieval["cases"]:
                    if not case["passed"]:
                        print(f"  FAIL retrieval: {case['query']!r} -> {case['titles']}")
                print(f"[live:reply] {reply['passed']}/{reply['total']} passed")
                for scenario in reply["scenarios"]:
                    mark = "PASS" if scenario["passed"] else "FAIL"
                    print(f"  {mark} {scenario['name']}: judge={scenario['judge_pass']} {scenario['judge_reason']}")
                    if scenario["deterministic_notes"]:
                        print(f"       notes: {'; '.join(scenario['deterministic_notes'])}")
                print(f"[live] eval shop model cost this run: {live['shop_cost_toman']:.2f} toman")
                ok = ok and retrieval["passed"] and reply["all_passed"]
    else:
        print("[live] skipped (pass --live with RUN_EVALS=1 and EVAL_DATABASE_URL to run)")

    if not args.no_report:
        path = _write_report(report)
        print(f"report: {path}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

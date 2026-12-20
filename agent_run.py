"""Agentic run: the full Savdo pipeline as a streamed step log.

One run = understanding -> searching -> filtering -> asking -> haggling
-> card. Steps are appended as the pipeline progresses so the web Agent
Console can poll and animate real work, not a canned animation. Every
number in the log comes from the live pipeline (real sources, real
classification, real engine haggle). Haggling with live listings uses
the scripted simulation seller (labeled in the log) until a Telegram
session is connected; the same flow code runs the live path.
"""

from __future__ import annotations

import concurrent.futures
import threading
import time
import uuid

from search.characteristics import characteristics_of, classify
from search.funnel import _is_parts_title, make_card, register_cards
from search.requests import BuyerRequest

_RUNS: dict[str, dict] = {}
_LOCK = threading.Lock()
_MAX_RUNS = 40

# Reliability budgets (seconds). Module-level so tests can shrink them.
SOURCE_TIMEOUT_S = 12.0   # per-source fetch deadline
RUN_DEADLINE_S = 45.0     # overall run deadline -> finish with partials
STALE_AFTER_S = 90.0      # watchdog: running longer than this -> error


def _elapsed(run: dict) -> float:
    return time.time() - run["started_at"]


def _new_run(params: dict) -> dict:
    run = {
        "id": uuid.uuid4().hex[:12],
        "status": "running",
        "params": params,
        "steps": [],
        "result": None,
        "error": None,
        "started_at": time.time(),
        "finished_at": None,
        "summary": "",
    }
    with _LOCK:
        _RUNS[run["id"]] = run
        while len(_RUNS) > _MAX_RUNS:
            _RUNS.pop(next(iter(_RUNS)))
    return run


def get_run(run_id: str) -> dict | None:
    with _LOCK:
        run = _RUNS.get(run_id)
        if run is not None:
            _watchdog(run)
        return run


def _watchdog(run: dict) -> None:
    """Never leave a run in 'running' forever.

    A run still marked running after STALE_AFTER_S is dead (its thread
    crashed outside the guarded path or is wedged in a source). Mark it
    error with an honest message so the console stops polling forever.
    Caller must hold _LOCK.
    """
    if run.get("status") != "running":
        return
    if _elapsed(run) <= STALE_AFTER_S:
        return
    run["status"] = "error"
    run["finished_at"] = time.time()
    run["error"] = (
        f"Run timed out after {STALE_AFTER_S:.0f}s without finishing. "
        "Please run the agent again."
    )
    run["steps"].append({
        "n": len(run["steps"]) + 1,
        "kind": "error",
        "title": "Run timed out",
        "detail": "The agent did not finish in time. Nothing was sent to any seller. Please try again.",
        "data": {"timed_out": True},
        "at": round(_elapsed(run), 2),
    })


def recent_runs(limit: int = 8) -> list[dict]:
    """Summaries of the most recent completed runs, newest first.

    Used by the live activity strip. Only runs that actually finished
    (done) are included; timestamps are the real finished_at values.
    """
    with _LOCK:
        runs = [r for r in _RUNS.values() if r.get("status") == "done"]
        for r in runs:
            _watchdog(r)
    runs.sort(key=lambda r: r.get("finished_at") or 0, reverse=True)
    out = []
    for run in runs[:limit]:
        result = run.get("result") or {}
        cards = result.get("cards") or []
        best_savings = max((c.get("savings_uzs") or 0) for c in cards) if cards else 0
        out.append({
            "id": run["id"],
            "query": (run["params"].get("q") or run["params"].get("query") or "").strip(),
            "summary": run.get("summary") or "",
            "funnel": result.get("funnel") or {},
            "best_savings_uzs": best_savings,
            "started_at": run["started_at"],
            "finished_at": run.get("finished_at"),
        })
    return out


def _fetch_source(name: str, fn, query: str):
    """Fetch one source with a deadline and one retry on exception.

    Returns (listings, timed_out). A slow source never blocks the run:
    on timeout we return an honest zero and move on. A source that
    raises gets exactly one retry before we accept the zero.
    """
    for attempt in (1, 2):
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        try:
            future = executor.submit(fn, query)
            return future.result(timeout=SOURCE_TIMEOUT_S), False
        except concurrent.futures.TimeoutError:
            print(f"[agent] source {name} slow: no answer in {SOURCE_TIMEOUT_S:.0f}s, continuing")
            return [], True
        except Exception as exc:
            if "interpreter shutdown" in str(exc):
                return [], False  # process is exiting; retrying is pointless
            print(f"[agent] source {name} crashed (attempt {attempt}): "
                  f"{type(exc).__name__}: {exc}")
            if attempt == 2:
                return [], False
        finally:
            executor.shutdown(wait=False, cancel_futures=True)
    return [], False


def _emit(run: dict, kind: str, title: str, detail: str = "", data: dict | None = None):
    run["steps"].append({
        "n": len(run["steps"]) + 1,
        "kind": kind,
        "title": title,
        "detail": detail,
        "data": data or {},
        "at": round(time.time() - run["started_at"], 2),
    })


def _category_of(query: str, params: dict) -> str:
    cat = (params.get("category") or "").strip().lower()
    if cat in ("car", "phone", "rent"):
        return cat
    q = query.lower()
    car_words = ("cobalt", "nexia", "lacetti", "spark", "malibu", "bmw", "chevrolet",
                 "toyota", "kia", "hyundai", "gentra", "damas", "matiz", "tahoe")
    if any(w in q for w in car_words):
        return "car"
    if any(w in q for w in ("rent", "ijara", "kvartira", "квартир", "аренд")):
        return "rent"
    return "phone"


def build_request(params: dict) -> BuyerRequest:
    """Agent Console input (free text + budget) -> structured request."""
    q = (params.get("q") or params.get("query") or "").strip()
    budget_raw = str(params.get("budget") or "").strip()
    category = _category_of(q, params)
    merged = dict(params)
    merged["category"] = category
    if category == "phone" and not merged.get("model"):
        merged["model"] = q
    if category == "car" and not merged.get("model"):
        merged["model"] = q
    # Free-text console constrains only what the buyer stated; damage
    # flags still demote listings from "best option" (see funnel).
    if category == "rent" and not merged.get("rooms"):
        merged["rooms"] = "2"
    # Console sends budget_usd; the structured form sends budget in
    # mln UZS (from_params handles that). USD wins when present.
    usd_raw = str(params.get("budget_usd") or "").replace(",", "").strip()
    if usd_raw:
        from search.normalize import uzs_per_usd
        try:
            merged["budget_uzs"] = str(int(round(float(usd_raw) * uzs_per_usd())))
            merged.pop("budget", None)
        except ValueError:
            pass
    req = BuyerRequest.from_params(merged)
    return req


def _execute(run: dict, sources=None, seller_factory=None):
    from engine.flow import FlowResult, run_flow
    from search import search_market
    from search.agent import dedupe
    from search.condition import extract_condition
    from search.funnel import _default_seller_factory
    from search.sources import search_birbir, search_olx, search_telegram_channels
    from search.sources.telegram_channels import post_matches

    params = run["params"]
    try:
        # 1. Understanding -------------------------------------------------
        request = build_request(params)
        req_dict = request.to_dict()
        run["summary"] = request.summary()
        known = {k: v for k, v in req_dict.items() if v not in (None, "", [], 0)}
        _emit(run, "understanding", "Understanding your request",
              request.summary(), {"request": known, "category": request.category,
                                  "budget_usd": request.budget_usd()})

        # 2. Searching ------------------------------------------------------
        # Each source gets a hard deadline (SOURCE_TIMEOUT_S) and one
        # retry on exception, so one slow or down source cannot hang
        # or sink the whole run.
        fns = sources or {"olx": search_olx, "birbir": search_birbir,
                          "telegram": search_telegram_channels}
        listings, source_counts = [], {}
        for name, fn in fns.items():
            found, timed_out = _fetch_source(name, fn, request.query_text())
            source_counts[name] = len(found)
            listings.extend(found)
            _label = {"olx": "OLX", "birbir": "Birbir", "telegram": "Telegram markets"}.get(name, name)
            if timed_out:
                _emit(run, "searching", f"{_label} source slow, continuing",
                      f"no answer in {SOURCE_TIMEOUT_S:.0f}s, moving on with the other sources",
                      {"source": name, "count": 0, "timed_out": True,
                       "sources": dict(source_counts)})
            else:
                _emit(run, "searching", f"Searched {_label}",
                      f"{len(found)} listings", {"source": name, "count": len(found),
                                                 "sources": dict(source_counts)})
        listings = dedupe(listings)
        relevant = [l for l in listings if post_matches(l.text, request.query_text())]
        if relevant:
            listings = relevant
        seen = len(listings)
        _emit(run, "searching", "Search complete",
              f"{seen} listings to check", {"seen": seen, "sources": source_counts})

        # 3. Filtering ------------------------------------------------------
        for listing in listings:
            extract_condition(listing)
        factory = seller_factory or _default_seller_factory
        flows, text_match = [], 0
        verdict_rows = []
        pending = []
        for listing in listings:
            chars = characteristics_of(listing)
            if request.category == "car":
                from search.rank import is_moto_listing
                if _is_parts_title(listing) or is_moto_listing(listing) or (
                        listing.price_usd is not None and listing.price_usd < 300):
                    flows.append(FlowResult(
                        listing=listing, verdict_status="fails", outcome="filter_fail",
                        seller_price_uzs=listing.price_uzs, chars=chars,
                        transcript=[("system", "Filter: parts/accessory or motorcycle, not a car. No haggle.")]))
                    verdict_rows.append({"title": listing.title, "verdict": "fails",
                                         "why": "parts/motorcycle, not a car"})
                    continue
            from search.funnel import _is_service_title
            if request.category == "phone" and _is_service_title(listing):
                flows.append(FlowResult(
                    listing=listing, verdict_status="fails", outcome="filter_fail",
                    seller_price_uzs=listing.price_uzs, chars=chars,
                    transcript=[("system", "Filter: unlock/repair service, not a phone for sale. No haggle.")]))
                verdict_rows.append({"title": listing.title, "verdict": "fails",
                                     "why": "unlock/repair service"})
                continue
            verdict = classify(chars, request)
            if verdict.status == "fails":
                flows.append(FlowResult(
                    listing=listing, verdict_status="fails", outcome="filter_fail",
                    seller_price_uzs=listing.price_uzs, chars=chars,
                    transcript=[("system", f"Filter: fails ({', '.join(verdict.failed_fields)}). No haggle.")]))
                verdict_rows.append({"title": listing.title, "verdict": "fails",
                                     "why": ", ".join(verdict.failed_fields)})
                continue
            text_match += 1
            verdict_rows.append({"title": listing.title, "verdict": verdict.status,
                                 "missing": list(verdict.missing_fields)})
            pending.append(listing)
        _emit(run, "filtering", "Filtering by characteristics",
              f"{seen} seen · {text_match} match your request",
              {"seen": seen, "text_match": text_match, "verdicts": verdict_rows[:12]})

        # 4+5. Asking + haggling -------------------------------------------
        # Overall deadline: past RUN_DEADLINE_S we stop starting new
        # haggles and finish with the partial results gathered so far,
        # with an honest note in the log instead of a hang.
        confirmed = agreed = 0
        haggle_rows = []
        deadline_hit = False
        for listing in pending:
            if _elapsed(run) > RUN_DEADLINE_S:
                deadline_hit = True
                break
            flow = run_flow(request, listing, seller=factory(request, listing))
            flows.append(flow)
            if flow.clarified or flow.verdict_status == "matches":
                if flow.outcome != "unconfirmed":
                    confirmed += 1
            if flow.agreed:
                agreed += 1
            questions = [t for who, t in flow.transcript if who == "bot"][:1]
            haggle_rows.append({
                "title": listing.title, "outcome": flow.outcome,
                "seller_price_uzs": flow.seller_price_uzs,
                "agreed_price_uzs": flow.agreed_price_uzs,
                "first_question": questions[0] if questions else "",
                "transcript": [[w, t] for w, t in flow.transcript],
            })
        if deadline_hit:
            _emit(run, "haggling", "Time limit reached, finishing with partial results",
                  f"Stopped after {RUN_DEADLINE_S:.0f}s with {len(haggle_rows)} of "
                  f"{len(pending)} haggles done. Results below are real but partial.",
                  {"deadline_s": RUN_DEADLINE_S, "partial": True,
                   "haggles_done": len(haggle_rows), "haggles_total": len(pending)})
        _emit(run, "asking", "Asking sellers for missing details",
              f"{confirmed} sellers confirmed the details",
              {"confirmed": confirmed,
               "questions": [h["first_question"] for h in haggle_rows if h["first_question"]][:4]})
        budget_uzs = request.budget_uzs or 0
        over = [h for h in haggle_rows
                if h["agreed_price_uzs"] and budget_uzs and h["agreed_price_uzs"] > budget_uzs]
        _emit(run, "haggling", "Haggling, never above your budget",
              f"{agreed} deals inside budget · simulated sellers on real listings",
              {"agreed": agreed, "haggles": haggle_rows[:6],
               "over_budget_offers": len(over), "budget_uzs": budget_uzs})

        # 6. Card ------------------------------------------------------------
        def _quality(flow):
            chars = flow.chars
            paint = chars.paint_parts if chars and chars.paint_parts is not None else 1
            mileage = chars.mileage_km if chars and chars.mileage_km is not None else 10**9
            battery = -(chars.battery_pct or 0) if chars else 0
            return (paint, mileage, battery, flow.agreed_price_uzs or 10**18)

        from search.funnel import is_flagged_listing
        agreed_flows = sorted((f for f in flows if f.agreed), key=_quality)
        clean_agreed = [f for f in agreed_flows if not is_flagged_listing(f.listing)]
        flagged_agreed = [f for f in agreed_flows if is_flagged_listing(f.listing)]
        other_flows = [f for f in flows if not f.agreed and f.outcome != "filter_fail"]
        cards = []
        for i, flow in enumerate(clean_agreed[:3]):
            cards.append(make_card(request, flow, status="best" if i == 0 else "backup"))
        for flow in flagged_agreed:
            if len(cards) >= 5:
                break
            cards.append(make_card(request, flow, status="flagged"))
        for flow in other_flows:
            if len(cards) >= 5:
                break
            status = "no_deal" if flow.outcome in ("walked_away", "handoff") else "unconfirmed"
            cards.append(make_card(request, flow, status=status))
        register_cards(cards)
        card_dicts = [c.to_dict() for c in cards]
        best = card_dicts[0] if card_dicts else None
        _emit(run, "card", "Your best option is ready" if best else "No deal inside budget yet",
              (f"{best['title']} · saves {best['savings_uzs']:,} so'm" if best
               else "Savdo keeps watching and writes first when a match appears."),
              {"cards": card_dicts, "best": best})

        # Search results for the marketplace grid + budget-gap check:
        # rank the listings this run already fetched (no second fetch).
        from search import ranked_to_dicts
        from search.rank import rank_listings
        ranked = rank_listings(listings, request.budget_usd())[:12]
        search = {
            "query": request.query_text(),
            "budget_usd": request.budget_usd(),
            "sources": source_counts,
            "results": ranked_to_dicts(ranked),
        }
        run["result"] = {
            "request": req_dict,
            "funnel": {"seen": seen, "text_match": text_match,
                       "confirmed": confirmed, "agreed": agreed},
            "sources": source_counts,
            "cards": card_dicts,
            "search": search,
        }
        run["finished_at"] = time.time()
        run["status"] = "done"
    except Exception as exc:  # never leave a run hanging
        print(f"[agent] run {run['id']} failed: {type(exc).__name__}: {exc}")
        run["error"] = f"{type(exc).__name__}: {exc}"
        run["finished_at"] = time.time()
        run["status"] = "error"


def start_run(params: dict, sources=None, seller_factory=None, sync: bool = False) -> dict:
    run = _new_run(params)
    if sync:
        _execute(run, sources=sources, seller_factory=seller_factory)
    else:
        threading.Thread(target=_execute, args=(run,),
                         kwargs={"sources": sources, "seller_factory": seller_factory},
                         daemon=True).start()
    return run


def public_run(run: dict) -> dict:
    return {
        "id": run["id"], "status": run["status"], "steps": run["steps"],
        "result": run["result"], "error": run["error"],
        "started_at": run.get("started_at"),
        "finished_at": run.get("finished_at"),
    }

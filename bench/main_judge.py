# -*- coding: utf-8 -*-
"""Answer/judge official 2.2 sealed main items using Bailian DeepSeek v4.1 Flash.

Reads refs JSONL from interface/run.py, calls the Bailian OpenAI-compatible API for the
answer and the official judge template, scores with the official bench22/scoring.py and
writes resumable outputs + summary. Secrets are read only from env BAILIAN_API_KEY.
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OFFICIAL = Path(os.environ.get("XJ_BENCH_ROOT", "bench22-official")).resolve()
HARNESS = OFFICIAL / "harness"
sys.path.insert(0, str(HARNESS))
from bench22 import scoring  # noqa: E402

JUDGE_TEMPLATE = (HARNESS / "bench22" / "prompts" / "judge.md").read_text(encoding="utf-8")
JUDGE_SHA = hashlib.sha256(JUDGE_TEMPLATE.encode("utf-8")).hexdigest()
PRICES = json.loads((HARNESS / "bench22" / "prices.json").read_text(encoding="utf-8"))
FLASH = PRICES["models"]["deepseek-v4.1-flash"]
IN_CNY_PER_M = FLASH["in_per_mtok"]
OUT_CNY_PER_M = FLASH["out_per_mtok"]
MODEL = "deepseek-v4.1-flash"
BASE_DEFAULT = "https://dashscope.aliyuncs.com/compatible-mode/v1"

LOCK = threading.Lock()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def load_jsonl(path):
    out = []
    if Path(path).exists():
        with Path(path).open(encoding="utf-8-sig") as f:
            for line in f:
                if line.strip():
                    out.append(json.loads(line))
    return out


def read_jsonl(path):
    with Path(path).open(encoding="utf-8-sig") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def append_jsonl(path, row):
    with LOCK:
        with Path(path).open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def numbered(xs):
    return "\n".join(f"[{i}] {x}" for i, x in enumerate(xs)) if xs else "（无）"


def date_check(item):
    dm = item.get("date_math")
    if not dm:
        return "无"
    keep = {k: dm[k] for k in ("event_date", "event_weekday", "what", "speaker_date", "speaker_weekday") if k in dm}
    return json.dumps(keep, ensure_ascii=False)


def judge_prompt(item, reference, answer):
    r = item.get("rubric") or {}
    return JUDGE_TEMPLATE.format(
        now=item["now"], question=item["question"], required=numbered(r.get("required")),
        forbidden=numbered(r.get("forbidden")), tempting=numbered(r.get("tempting_fabrications")),
        unknown=numbered(r.get("unknown")), acceptable=numbered(r.get("acceptable")),
        date_check=date_check(item), reference=reference or "（无）", answer=answer)


from bench22.runner import parse_json


def make_answer_prompt(ref, item):
    p = ref.get("prompt") or ""
    if not p:
        p = ref.get("reference") or ""
    tail = f"\n\n【现在】{item['now']}\n用户：{item['question']}"
    if tail not in p:
        # interface prompt normally already ends with this tail; only append if absent
        if not p.rstrip().endswith(f"用户：{item['question']}"):
            p = p + tail
    return p


def api_call(base, key, messages, max_tokens=700):
    url = base.rstrip("/") + "/chat/completions"
    payload = {
        "model": MODEL,
        "messages": messages,
        "temperature": 0,
        "max_tokens": max_tokens,
        "enable_thinking": False,
    }
    opencode = "opencode.ai" in base
    if opencode:
        payload.pop("enable_thinking", None)
        payload["thinking"] = {"type": "disabled"}
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    last = None
    for attempt in range(6):
        headers = {
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "User-Agent": "xiaojing-formal-eval/1.0",
        }
        if opencode:
            headers["x-opencode-session"] = "xiaojing-main-quick"
        req = urllib.request.Request(url, data=data, method="POST", headers=headers)
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                body = json.loads(r.read().decode("utf-8"))
            el = time.time() - t0
            ch = (body.get("choices") or [{}])[0]
            msg = ch.get("message") or {}
            content = msg.get("content") or ""
            u = body.get("usage") or {}
            return {
                "content": content,
                "finish": ch.get("finish_reason"),
                "model": body.get("model"),
                "prompt_tokens": int(u.get("prompt_tokens") or 0),
                "completion_tokens": int(u.get("completion_tokens") or 0),
                "cached_tokens": int((u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0),
                "seconds": round(el, 3),
            }
        except urllib.error.HTTPError as e:
            raw = e.read(3000).decode("utf-8", "replace")
            last = f"HTTP {e.code}: {raw[:500]}"
            if e.code in (429, 500, 502, 503, 504) or "rate" in raw.lower():
                time.sleep(min(30, (1.5 ** attempt) + 0.4 * (attempt + 1)))
                continue
            raise RuntimeError(last)
        except Exception as e:  # network/timeout/json
            last = f"{type(e).__name__}: {str(e)[:400]}"
            time.sleep(min(30, (1.5 ** attempt) + 0.4 * (attempt + 1)))
    raise RuntimeError("api_call failed: " + str(last))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refs", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-cost-cny", type=float, default=25.0)
    ap.add_argument("--max-tokens", type=int, default=700)
    ap.add_argument("--judge-max-tokens", type=int, default=700)
    ap.add_argument("--base", default=os.environ.get("BAILIAN_BASE_URL", BASE_DEFAULT))
    ap.add_argument("--only-ids", default="", help="comma separated ids for smoke")
    a = ap.parse_args()
    key = os.environ.get("BAILIAN_API_KEY", "")
    if not key:
        raise SystemExit("BAILIAN_API_KEY not set")
    out = Path(a.out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    refs = list(read_jsonl(a.refs))
    ref_by = {r["id"]: r for r in refs}
    inputs = list(read_jsonl(OFFICIAL / "dataset" / "sealed" / "exam-inputs.jsonl"))
    keys = {r["id"]: r for r in read_jsonl(OFFICIAL / "dataset" / "sealed" / "answer-key.jsonl")}
    items = []
    for it in inputs:
        k = keys.get(it["id"])
        if not k or k.get("kind") != "main" or it["id"] not in ref_by:
            continue
        merged = dict(k)
        merged.update({"question": it["question"], "now": it["now"], "persona": it["persona"]})
        items.append(merged)
    if a.only_ids:
        ids = set(x for x in a.only_ids.split(",") if x)
        items = [x for x in items if x["id"] in ids]
    if a.limit:
        items = items[:a.limit]
    ans_path = out / "answers.jsonl"
    jud_path = out / "judgments.jsonl"
    use_path = out / "usage.jsonl"
    old_answers = {r["id"]: r for r in load_jsonl(ans_path)}
    old_jud = {r["id"]: r for r in load_jsonl(jud_path)}
    old_usage = load_jsonl(use_path)

    state = {"in_tok": sum(int(r.get("prompt_tokens") or 0) for r in old_usage if r.get("phase") in ("answer", "judge")),
             "out_tok": sum(int(r.get("completion_tokens") or 0) for r in old_usage if r.get("phase") in ("answer", "judge")),
             "sec": 0.0}

    def api_cost():
        return (state["in_tok"] * IN_CNY_PER_M + state["out_tok"] * OUT_CNY_PER_M) / 1e6

    def log_usage(row):
        with LOCK:
            state["in_tok"] += int(row.get("prompt_tokens") or 0)
            state["out_tok"] += int(row.get("completion_tokens") or 0)
            state["sec"] += float(row.get("seconds") or 0)
        append_jsonl(use_path, row)

    t_start = time.time()
    done = {"ans": 0, "jud": 0}
    lock2 = threading.Lock()

    def one(item):
        iid = item["id"]
        ref = ref_by[iid]
        if iid in old_answers:
            ansrow = old_answers[iid]
        else:
            if api_cost() >= a.max_cost_cny:
                raise RuntimeError(f"cost cap reached {api_cost():.3f} >= {a.max_cost_cny}")
            prompt = make_answer_prompt(ref, item)
            r = api_call(a.base, key, [{"role": "user", "content": prompt}], max_tokens=a.max_tokens)
            ansrow = {"id": iid, "persona": item["persona"], "answer": r["content"],
                      "prompt_tokens": r["prompt_tokens"], "completion_tokens": r["completion_tokens"],
                      "finish": r["finish"], "model": r.get("model"), "seconds": r["seconds"],
                      "prompt_chars": len(prompt), "memory_chars": len(ref.get("reference") or ""),
                      "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest()}
            append_jsonl(ans_path, ansrow)
            log_usage({"id": iid, "phase": "answer", "prompt_tokens": r["prompt_tokens"],
                       "completion_tokens": r["completion_tokens"], "seconds": r["seconds"],
                       "cached_tokens": r.get("cached_tokens", 0)})
            with lock2:
                done["ans"] += 1
                if done["ans"] % 25 == 0:
                    log(f"answered {done['ans']} api_cost~¥{api_cost():.3f}")
        if iid in old_jud:
            return
        if api_cost() >= a.max_cost_cny:
            raise RuntimeError(f"cost cap reached {api_cost():.3f} >= {a.max_cost_cny}")
        jp = judge_prompt(item, ref.get("reference") or "", ansrow["answer"])
        j = None
        lastj = None
        for attempt in range(3):
            r = api_call(a.base, key, [{"role": "user", "content": jp}], max_tokens=a.judge_max_tokens)
            log_usage({"id": iid, "phase": "judge", "attempt": attempt, "prompt_tokens": r["prompt_tokens"],
                       "completion_tokens": r["completion_tokens"], "seconds": r["seconds"],
                       "cached_tokens": r.get("cached_tokens", 0)})
            lastj = r
            try:
                j = parse_json(r["content"])
                break
            except Exception:
                continue
        if not isinstance(j, dict):
            j = {"required": [], "reason": "judge-format-failure"}
        row = {"id": iid, "persona": item["persona"], "judge": j,
               "pass": scoring.judge_pass(j), "points": scoring.points(j),
               "judge_prompt_sha256": JUDGE_SHA, "scoring_version": "bench22-score-v1",
               "answer_sha256": hashlib.sha256(ansrow["answer"].encode("utf-8")).hexdigest(),
               "judge_seconds": (lastj or {}).get("seconds")}
        append_jsonl(jud_path, row)
        with lock2:
            done["jud"] += 1
            if done["jud"] % 25 == 0:
                log(f"judged {done['jud']} api_cost~¥{api_cost():.3f}")

    log(f"start items={len(items)} refs={len(refs)} workers={a.workers}")
    errs = []
    with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(one, it): it["id"] for it in items}
        for n, f in enumerate(cf.as_completed(futs), 1):
            try:
                f.result()
            except Exception as e:
                errs.append({"id": futs[f], "error": str(e)[:500]})
                log("ERROR", futs[f], str(e)[:300])
    # reload final rows
    ans_all = {r["id"]: r for r in load_jsonl(ans_path)}
    jud_all = {r["id"]: r for r in load_jsonl(jud_path)}
    use_all = load_jsonl(use_path)
    passed = {k: v["pass"] for k, v in jud_all.items() if k in {i["id"] for i in items}}
    # score per board
    summary = {"model": MODEL, "judge_prompt_sha256": JUDGE_SHA, "refs": str(Path(a.refs).resolve()),
               "started": time.strftime("%Y-%m-%d %H:%M:%S"), "elapsed_sec": round(time.time() - t_start, 1),
               "items_target": len(items), "errors": errs[:50], "n_errors": len(errs),
               "boards": {}, "costs": {}}
    for persona in sorted({i["persona"] for i in items}):
        pit = [i for i in items if i["persona"] == persona]
        judged = [i for i in pit if i["id"] in jud_all]
        pj = {i["id"]: jud_all[i["id"]]["pass"] for i in judged}
        units = [u for u in scoring.build_units(judged) if all(i in pj for i in u["ids"])]
        bs = scoring.board_scores(units, pj)
        ci = scoring.bootstrap_A(units, pj, n_boot=scoring.CONFIG.get("bootstrap_draws", 2000))
        # cost per board (answer+judge actual usage; and memory-in-prompt flash input price)
        urows = [r for r in use_all if r.get("id", "").startswith(persona) and r.get("phase") in ("answer", "judge")]
        in_tok = sum(int(r.get("prompt_tokens") or 0) for r in urows)
        out_tok = sum(int(r.get("completion_tokens") or 0) for r in urows)
        api_c = (in_tok * IN_CNY_PER_M + out_tok * OUT_CNY_PER_M) / 1e6
        mem_tok = 0.0
        for i in judged:
            ar = ans_all.get(i["id"])
            if not ar:
                continue
            try:
                ratio = len(ref_by[i["id"]].get("reference") or "") / max(1, int(ar.get("prompt_chars") or 1))
            except Exception:
                ratio = 0.0
            mem_tok += int(ar.get("prompt_tokens") or 0) * ratio
        mem_cost = mem_tok * IN_CNY_PER_M / 1e6
        summary["boards"][persona] = {
            "n_target": len(pit), "n_judged": len(judged),
            "A": round(bs["A"], 2), "D_daily": round(bs["D"], 2), "L_long": round(bs["L"], 2),
            "pass_pct": round(bs["pass_pct"], 2), "A_traffic": round(bs["A_traffic"], 2),
            "n_units": bs["n_units"], "n_daily": bs["n_daily"], "n_long": bs["n_long"],
            "n_pairs": bs["n_pairs"],
            "A_interval95": None if ci is None else [round(ci["lo"], 2), round(ci["hi"], 2)],
            "by_type": scoring.by_type(units, pj),
            "mean_points": round(sum(jud_all[i["id"]]["points"] for i in judged) / len(judged), 4) if judged else None,
            "judge_format_failures": sum(1 for i in judged if not (jud_all[i["id"]].get("judge") or {}).get("required")),
            "api_in_tokens": in_tok, "api_out_tokens": out_tok,
            "api_cost_cny_est": round(api_c, 4),
            "mem_tokens_est": round(mem_tok, 1),
            "cost_C_memory_only_est": round(mem_cost, 4),
        }
        summary["costs"][persona] = summary["boards"][persona]
    all_rows = [r for r in use_all if r.get("phase") in ("answer", "judge")]
    total_in = sum(int(r.get("prompt_tokens") or 0) for r in all_rows)
    total_out = sum(int(r.get("completion_tokens") or 0) for r in all_rows)
    summary["api_cost_est_cny"] = round((total_in * IN_CNY_PER_M + total_out * OUT_CNY_PER_M) / 1e6, 4)
    summary["api_tokens"] = {"in": total_in, "out": total_out}
    summary["memory_only_C_est_cny"] = round(sum(b["cost_C_memory_only_est"] for b in summary["boards"].values()), 4)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    log("DONE", json.dumps({"boards": {p: {"A": b["A"], "D": b["D_daily"], "L": b["L_long"], "n": b["n_judged"]}
                                       for p, b in summary["boards"].items()},
                            "api_cost_est_cny": summary["api_cost_est_cny"], "errors": len(errs)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

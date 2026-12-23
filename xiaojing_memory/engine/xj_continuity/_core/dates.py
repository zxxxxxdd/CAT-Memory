#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Astra E5b diagnostic fork of DS P1 E5. Synthetic prototype only.
Original notes below.

Astra E4-review -> E5 instructions (2026-12-15):
  1. Calendar: yearly by month/day (12-15 clinic is NOT hit on 12-22); weekly by
     weekday and never before the effective date; a date fact without an explicit
     repeat stays a fact; narrative time vs event time is separated ("周一说约了
     下周二 9:30" said on 11-16 -> 11-24 09:30); unresolved conflicts stay empty;
     relative time is resolved on Beijing natural days (08:00 only marks archive).
  2. Events and evidence are de-duplicated separately: one turn can carry two
     events; one event can have several quotes.  Identity is (object/action, date)
     first, then quote turns are derived for scoring compatibility.  Prep /
     reminder-off / reschedule / cancel / done stay attached to the appointment.
     Incomplete evidence is never an active to-do.
  3. Evidence-level role binding: a clause's role is the speaker of that clause.
     Assistant-only promises are kept in ``assistant_promises`` / ``quotes[role]``
     and never counted as the owner's own words.  Assistant proposals need a user
     confirmation to become an event.
  4. A thread view per event: date, time, prep cues, reminder agreement, status,
     and all source quotes.

The old v3 extractor and T3 stay frozen; this module is only used by the new
independent entry (E_new) and by the synthetic E5 tests.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone

TZ = timezone(timedelta(hours=8))
OWNER_SCOPE = "owner_dm"

AFTERNOON = {"下午", "傍晚", "晚上", "夜里", "今晚", "明晚"}
MIDNIGHT = {"凌晨"}

REL_OFF = {"大后天": 3, "后天": 2, "明天": 1, "明晚": 1, "明早": 1, "明儿": 1,
           "今天": 0, "今日": 0, "今早": 0, "今晚": 0,
           "昨天": -1, "昨晚": -1, "前天": -2, "大前天": -3}
REL_PERIOD = {"今晚": "evening", "明晚": "evening", "今早": "morning", "明早": "morning",
              "明晚": "evening", "明儿": "morning"}

CN = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7,
      "八": 8, "九": 9}
WD = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6, "末": 5}

# ---------------- token regexes (order matters; first match masks the span) -------------
P_YEARLY = re.compile(r"每\s*年\s*(?:的)?\s*([0-9]{1,2}|[零一二两三四五六七八九十]{1,3})\s*月\s*([0-9]{1,2}|[零一二两三四五六七八九十]{1,3})\s*[日号]?")
P_MONTHLY = re.compile(r"每\s*(?:个)?月\s*([0-9]{1,2}|[零一二两三四五六七八九十]{1,3})\s*[号日]")
P_WEEKLY = re.compile(r"每\s*(?:个)?\s*(?:周|星期|礼拜)\s*([一二三四五六日天])")
P_ISO = re.compile(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})")
P_MD = re.compile(r"([0-9]{1,2}|[零一二两三四五六七八九十]{1,3})\s*月\s*([0-9]{1,2}|[零一二两三四五六七八九十]{1,3})\s*[日号]")
P_DOM_MONTH = re.compile(r"(这个月|本月|这月|下个月|下月|上个月|上月)\s*([0-9]{1,2})\s*[号日]")
P_WEEKDAY = re.compile(r"(下下|下|本|这)?\s*(?:周|星期|礼拜)\s*([一二三四五六日天末])")
P_REL = re.compile("|".join(sorted(REL_OFF, key=len, reverse=True)))
P_DOM = re.compile(r"(?<![0-9月年生])([0-9]{1,2})\s*[号日]")

TIME_RE = re.compile(
    r"(?P<period>凌晨|早上|早晨|上午|中午|下午|傍晚|晚上|夜里|今晚|明晚|明早)?\s*"
    r"(?P<h>[0-9]{1,2}|[一二两三四五六七八九十]{1,3})\s*(?:点|时)"
    r"(?:\s*(?P<m>半|[0-5]?[0-9]|[一二三四五六七八九十]{1,3})\s*分?|(?P<q>一刻|三刻))?")
HHMM_RE = re.compile(r"(?<![0-9:])([01]?[0-9]|2[0-3])[:：]([0-5][0-9])")
DATE_FACT_RE = re.compile(r"生日|纪念日|忌日|周年")

FUTURE_RE = re.compile(r"明天|后天|大后天|明晚|明早|下周|下个月|下下|到时候|要|得|会|记得|提醒|别忘|安排|准备|约好|说好|计划|打算|定了|改到|改成|改期|挪到|推到|答应|提前|约了|预约")
PAST_RE = re.compile(r"新买的|买的|买了|去了|吃了|看了|做了|弄了|拿到了|收到|已经|刚(?:刚|才)?|上(?:周|个月|回)|昨天|前天|那次|以前|之前|当时|那次")
NEG_RE = re.compile(r"没有待办|没什么事|没事|不用|别去|不去|不想|取消了")
HYP_RE = re.compile(r"^(如果|要是|假如|万一|假装)")
PLAN_CUE = re.compile(r"要|得|会|记得|提醒|别忘|到时候|准备|定了|约了|约好|说好|答应|安排|计划|打算|提前|改到|改成|删|加|带|拿|买|去|到|开|见|做|取|交|看|打|送|接|还|查|办|参加|完成|弄|搞|发|寄|领|陪|搬|修|写|改|定|订|预约|核对|升级|备份|调价|交稿|复查|体检|洗牙|面试|会议|开会|电话|聚餐|吃饭|生日|周年|出发|回|起来|来")
CANCEL_RE = re.compile(r"取消(?:了)?|不去了|撤销|不办了|不参加(?:了)?|不开了|打不成了")
RESCHED_RE = re.compile(r"改到|改成|改期|挪到|推到|延到|换到|改一下|调到|延后")
DONE_RE = re.compile(r"(?:交完|完成|做完|弄完|搞定|办完|干完|结束|考完|面完|看完|开完)(?:了)?|交了|去了|办好了|弄好了|搞定了|结束了|已经交|已经办")
REMIND_OFF_RE = re.compile(r"(?:不用|别|不要|停|关(?:掉|一下)?).{0,3}提醒|提醒.{0,2}(?:关|停|取消)|关一下提醒|关提醒|别提醒|不用提醒|不用叫我|别叫我|取消提醒")
PREP_CUES = ("提前", "带上", "带好", "拿上", "别忘", "记得", "提醒", "熬夜", "空肚子", "别迟到",
             "早点", "准备", "收拾好", "头天", "前一天", "前一晚", "出门前", "到之前", "别忘了",
             "带上", "别让我", "打退堂鼓")
REMIND_CUES = ("记得", "提醒", "别忘", "叫我", "闹钟")
AFFIRM_RE = re.compile(r"^(好|好的|好嘞|好哒|好呀|行|行吧|可以|嗯|嗯嗯|收到|记下了|记着了|记住啦|没问题|ok|okay|对|对的|是的|当然|知道了|明白|明白了|了解|好呢|好，|好的，)[！!。.~\s]*$")
AFFIRM_START = re.compile(r"^(好|行|嗯|可以|收到|没问题|知道了|明白了|对|是的)[，,。！!~\s]")
REMIND_WORDS = re.compile(r"记得|提醒|别忘|一声|一下|到时候|叫我|闹钟|别忘了")
STRONG_EVENT_RE = re.compile(r"体检|面试|洗牙|复查|开会|会议|聚餐|吃饭|交稿|交费|缴费|取|送|接|考|出门|出发|参加|预约|约了|见|做|打|去|到|开|办|修|搬|买|订|定|写|寄|领|陪|还|查")

STOP_TOPIC = re.compile(r"对了|还有个事|另外|然后|那个|就是|其实|说起来|话说|我跟你讲|我跟你说|^[，,、\s]+|[，,、\s]+$")
TRAIL_PART = re.compile(r"[了吧呢啊呀哦嘛哈啦呗]+$")


def sha256_text(s: str) -> str:
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()


def parse_iso(s: str) -> datetime:
    s = (s or "").strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    d = datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=TZ)
    return d.astimezone(TZ)


def cn2int(s: str):
    s = (s or "").strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    if len(s) == 1 and s in CN:
        return CN[s]
    if "十" in s:
        a, _, b = s.partition("十")
        tens = CN.get(a, 0) if a else 1
        ones = CN.get(b, 0) if b else 0
        return tens * 10 + ones
    return None


def _mask_text(text, spans):
    out, last = [], 0
    for a, b in sorted(spans):
        if a > last:
            out.append(text[last:a])
        out.append(" ")
        last = max(last, b)
    if last < len(text):
        out.append(text[last:])
    return "".join(out)


def scan_date_tokens(text):
    """Return list of dicts {s,e,kind,data,narrative}.  Ordered by position."""
    toks, used = [], [False] * len(text)

    def free(a, b):
        return not any(used[a:b])

    def add(pat, kind, fn):
        for m in pat.finditer(text):
            if not free(m.start(), m.end()):
                continue
            for i in range(m.start(), m.end()):
                used[i] = True
            d = fn(m)
            if d is not None:
                toks.append({"s": m.start(), "e": m.end(), "kind": kind, "data": d})

    add(P_YEARLY, "yearly", lambda m: {"m": cn2int(m.group(1)), "d": cn2int(m.group(2))})
    add(P_MONTHLY, "monthly", lambda m: {"d": cn2int(m.group(1))})
    add(P_WEEKLY, "weekly", lambda m: {"wd": WD.get(m.group(1))})
    add(P_ISO, "iso", lambda m: {"y": int(m.group(1)), "m": int(m.group(2)), "d": int(m.group(3))})
    add(P_MD, "md", lambda m: {"m": cn2int(m.group(1)), "d": cn2int(m.group(2))})
    add(P_DOM_MONTH, "dom_month", lambda m: {"word": m.group(1), "d": int(m.group(2))})
    add(P_WEEKDAY, "weekday", lambda m: {"prefix": m.group(1) or "", "wd": WD.get(m.group(2))})
    add(P_REL, "rel", lambda m: {"off": REL_OFF[m.group(0)], "period": REL_PERIOD.get(m.group(0))})
    add(P_DOM, "dom", lambda m: {"d": int(m.group(1))})
    toks.sort(key=lambda x: x["s"])
    for x in toks:
        tail = text[x["e"]:x["e"] + 4]
        x["narrative"] = bool(re.match(r"^\s*(说|讲|提到|想起|告诉|聊|问|打电话|跟我|和我)", tail))
        x["period"] = x["data"].get("period") if x["kind"] == "rel" else None
    return toks


def parse_time(text):
    """Return (hh, mm, period, raw) or None.  Period words without a clock are
    not a time token (they only matter together with a date)."""
    m = TIME_RE.search(text)
    if m:
        h = cn2int(m.group("h"))
        if h is None or not (0 <= h <= 24):
            return None
        ms = m.group("m")
        if ms == "半":
            mm = 30
        elif ms:
            mm = cn2int(ms)
            if mm is None:
                mm = 0
        elif m.group("q") == "一刻":
            mm = 15
        elif m.group("q") == "三刻":
            mm = 45
        else:
            mm = 0
        if not (0 <= mm < 60):
            return None
        return h, mm, (m.group("period") or None), m.group(0)
    m = HHMM_RE.search(text)
    if m:
        return int(m.group(1)), int(m.group(2)), None, m.group(0)
    return None


def _apply_period(h, period):
    """Return (hh, minute_offset_days?) for evening hour handling."""
    if period in AFTERNOON and h < 12:
        h += 12
    if period in MIDNIGHT and h == 12:
        h = 0
    return h


def _week_start(d):
    return d - timedelta(days=d.weekday())


def _resolve_md(ref, m, d):
    if m is None or d is None or not (1 <= m <= 12) or not (1 <= d <= 31):
        return None
    try:
        cand = date(ref.year, m, d)
    except ValueError:
        return None
    if (cand - ref).days < -5:
        try:
            cand = date(ref.year + 1, m, d)
        except ValueError:
            return None
    return cand


def resolve_date(tok, ref):
    """Resolve an appointment date token relative to ``ref`` date."""
    k, d = tok["kind"], tok["data"]
    try:
        if k == "rel":
            return ref + timedelta(days=d["off"])
        if k == "iso":
            return date(d["y"], d["m"], d["d"])
        if k == "md":
            return _resolve_md(ref, d["m"], d["d"])
        if k == "dom":
            day = d["d"]
            if not (1 <= day <= 31):
                return None
            m, y = ref.month, ref.year
            if day < ref.day - 2:
                m += 1
                if m > 12:
                    y, m = y + 1, 1
            try:
                return date(y, m, day)
            except ValueError:
                return None
        if k == "dom_month":
            m, y = ref.month, ref.year
            w = d["word"]
            if w in ("下个月", "下月"):
                m += 1
            elif w in ("上个月", "上月"):
                m -= 1
            if m < 1:
                y, m = y - 1, 12
            elif m > 12:
                y, m = y + 1, 1
            return date(y, m, d["d"])
        if k == "weekday":
            wd = d["wd"]
            if wd is None:
                return None
            start = _week_start(ref)
            p = d["prefix"]
            if p == "下":
                start += timedelta(days=7)
            elif p == "下下":
                start += timedelta(days=14)
            elif p in ("本", "这"):
                pass
            else:
                start += timedelta(days=0)
                out = start + timedelta(days=wd)
                if out < ref:
                    out += timedelta(days=7)
                return out
            return start + timedelta(days=wd)
    except Exception:
        return None
    return None


def _next_recurring(kind, data, ref):
    """Next occurrence >= ref for yearly/monthly/weekly."""
    if kind == "yearly":
        m, d = data.get("m"), data.get("d")
        for add in (0, 1):
            try:
                cand = date(ref.year + add, m, d)
            except Exception:
                continue
            if cand >= ref:
                return cand
        return None
    if kind == "monthly":
        d = data.get("d")
        y, m = ref.year, ref.month
        for _ in range(13):
            try:
                cand = date(y, m, d)
            except Exception:
                m += 1
                if m > 12:
                    y, m = y + 1, 1
                continue
            if cand >= ref:
                return cand
            m += 1
            if m > 12:
                y, m = y + 1, 1
        return None
    if kind == "weekly":
        wd = data.get("wd")
        if wd is None:
            return None
        out = _week_start(ref) + timedelta(days=wd)
        if out < ref:
            out += timedelta(days=7)
        return out
    return None


# ------------------------------ object / topic ------------------------------
def _strip_spans(text, spans):
    return _mask_text(text, spans)


def make_topic(text, spans):
    t = _strip_spans(text, spans)
    t = re.sub(r"\[[^\]]{0,20}\]", " ", t)
    t = STOP_TOPIC.sub(" ", t)
    t = re.sub(r"^(?:我|你|他|她|它|我们|你们|他们|这|那|那个|这个|现在|刚才|然后|到时候|已经|还|又|就|也|都|先|再|就|打算|准备|想|要|得|会|可能|应该)+", "", t)
    t = re.sub(r"(?:了|吧|呢|啊|呀|哦|嘛|哈|啦|呗)\s*$", "", t)
    t = re.sub(r"\s+", "", t)
    t = TRAIL_PART.sub("", t)
    t = t.strip("，,、。.")
    return t[:32]


KEY_DROP = re.compile(r"[我你他她它们这那的了呢吧啊呀哦嗯嘛哈啦呗就在有没个一也就都还又和跟与把被给让对向从到去来说着过]")


def topic_key(topic):
    s = KEY_DROP.sub("", topic or "")
    return {s[i:i + 2] for i in range(max(0, len(s) - 1))} if len(s) >= 2 else set()


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _split_sentences(text):
    parts = re.split(r"(?<=[。！？!?；;\n])", text or "")
    return [p.strip() for p in parts if p and p.strip()]


def _split_clauses(sentence):
    return [c.strip() for c in re.split(r"[，,、]+", sentence) if c.strip()]


def _is_question(sent):
    s = (sent or "").strip()
    if s.endswith("?") or s.endswith("？"):
        return True
    if re.search(r"吗[。！!~\s]*$|吗[？?]?$", s):
        return True
    return False


def _affirm(text):
    s = (text or "").strip()
    return bool(AFFIRM_RE.match(s) or AFFIRM_START.match(s))


# ------------------------------- the store ---------------------------------
class EventStore:
    def __init__(self, now_iso):
        self.now = parse_iso(now_iso)
        self.today = self.now.date()
        self.cur_day = self.today  # day of the turn being fed (history is replayed)
        self.events = []
        self.uncertain = []
        self.proposals = []
        self.diag = Counter()
        self._seq = 0

    # -- helpers
    def _new(self, **kw):
        self._seq += 1
        e = {
            "event_id": "", "kind": "plan", "period": None, "anchor": None,
            "event_date": None, "time": None, "topic": "", "key": "",
            "status": "active", "reminder_off": False,
            "prep_cues": [], "reminder_quotes": [], "assistant_promises": [],
            "quotes": [], "evidence_turns": [], "owner_evidence": False,
            "proposed_by": "user", "current_turn": 0, "renderable": True,
            "incomplete": False, "source_time": None, "source_date": None,
        }
        e.update(kw)
        e["key"] = kw.get("key") or topic_key(e["topic"])
        if not e.get("event_id"):
            e["event_id"] = f"ev{self._seq:04d}"
        return e

    def _add(self, ev):
        self.events.append(ev)
        return ev

    def _open_events(self):
        return [e for e in self.events if e["status"] == "active"]

    def _recent_open(self, include_past=False, n_turns=3, cur_turn=0):
        out = []
        ref_day = self.cur_day if cur_turn else self.today
        for e in self._open_events():
            d = e["event_date"]
            if d and not include_past:
                try:
                    if date.fromisoformat(d) < ref_day:
                        continue
                except Exception:
                    pass
            if cur_turn and e["current_turn"] < cur_turn - n_turns:
                continue
            out.append(e)
        out.sort(key=lambda e: (e["current_turn"], e["event_id"]))
        return out

    def _future_open(self):
        """Open events that are still ahead (or undated), most recent first."""
        out = [e for e in self._open_events()
               if not e["event_date"] or e["event_date"] >= self.cur_day.isoformat()]
        out.sort(key=lambda e: (e["current_turn"], e["event_id"]))
        return out

    def _find_match(self, key, d, *, clock=None):
        # Strict identity for merging mentions. Never use absolute turn numbers.
        if not key or not d:
            return None
        matches = [e for e in self._open_events()
                   if e["kind"] == "plan" and e["event_date"] == str(d)
                   and e["key"] == key and not (clock and e["time"] and e["time"] != clock)]
        return matches[0] if len(matches) == 1 else None

    def _link(self, turn, key, d=None, clock=None, *, implicit=False, resched=False):
        # A weak or ambiguous link is allowed to remain unresolved.
        named, fallback = [], []
        for e in self._open_events():
            if e["kind"] != "plan" or not e["event_date"] or e["event_date"] < self.cur_day.isoformat():
                continue
            if not resched and d and str(d) != e["event_date"]:
                continue
            if not resched and clock and e["time"] and e["time"] != clock:
                continue
            same = bool(key and e["key"] and (e["key"] <= key or key <= e["key"]))
            if same:
                named.append(e)
            last = max([e["current_turn"]] + [q["turn"] for q in e["quotes"] if q["role"] == "user"])
            if implicit and 0 <= turn - last <= 2:
                fallback.append((last,e))
        if named:
            return named[0] if len(named) == 1 else None
        if len(fallback) == 1 and fallback[0][0] >= turn - 1:
            return fallback[0][1]
        return None

    def _quote(self, role, turn, sub, sent_sha=None):
        return {"turn": int(turn), "role": role, "text": sub[:200],
                "sha256": sha256_text(sub)}

    def _attach_quote(self, ev, role, turn, sub):
        q = self._quote(role, turn, sub)
        if not any(x["turn"] == q["turn"] and x["role"] == q["role"] and x["sha256"] == q["sha256"] for x in ev["quotes"]):
            ev["quotes"].append(q)
        if role == "user":
            ev["owner_evidence"] = True
        turns = sorted({x["turn"] for x in ev["quotes"]})
        ev["evidence_turns"] = turns

    # -- feed
    def feed(self, turns):
        for t in turns or []:
            if t.get("scope") != OWNER_SCOPE:
                self.diag["scope_skipped"] += 1
                continue
            turn_no = int(t.get("turn") or 0)
            try:
                day = parse_iso(t["time"]).date()
            except Exception:
                self.diag["bad_time"] += 1
                continue
            self._feed_turn(turn_no, day, t)

    def _feed_turn(self, turn_no, day, t):
        self.cur_day = day
        # pending assistant proposals from the immediately preceding turn
        if self.proposals:
            pending = [p for p in self.proposals if p["turn"] == turn_no - 1]
            self.proposals = []
            u = (t.get("user") or "").strip()
            if len(pending) == 1 and AFFIRM_RE.fullmatch(u):
                p = pending[0]
                ev = p["event"]
                if ev["key"] and ev["time"] and "你" in p["quote"] and len(ev["topic"]) >= 2 and re.search(r"体检|复查|面试|开会|洗牙|见面|上课|交稿", ev["topic"]):
                    existing = self._find_match(ev["key"],ev["event_date"], clock=ev["time"])
                    if existing is None:
                        # Don't duplicate an existing owner appointment at this time.
                        overlap = any(e["event_date"] == ev["event_date"] and
                                      (not e["time"] or e["time"] == ev["time"]) for e in self._open_events())
                        if not overlap:
                            ev["proposed_by"] = "assistant"
                            ev["renderable"] = False
                            self._add(ev)
                            self._attach_quote(ev, "assistant", p["turn"], p["quote"])
                            self._attach_quote(ev, "user", turn_no, u)
                            self.diag["proposal_confirmed"] += 1
        for role in ("user", "assistant"):
            text = t.get(role) or ""
            if not text.strip():
                continue
            self._feed_text(role, turn_no, day, text)

    def _feed_text(self, role, turn_no, day, text):
        self._thread_day = None
        self._thread_clock = None
        self._prior_clause = ""
        for sent in _split_sentences(text):
            q = _is_question(sent)
            for sub in _split_clauses(sent):
                self._feed_clause(role, turn_no, day, sub, q)
                self._prior_clause = sub

    def _feed_clause(self, role, turn_no, day, sub, is_question):
        sub = sub.strip()
        if len(sub) < 3:
            return
        toks = scan_date_tokens(sub)
        spans = [(x["s"], x["e"]) for x in toks]
        tm = parse_time(sub)
        tspan = None
        if tm:
            for m in TIME_RE.finditer(sub):
                tspan = (m.start(), m.end())
                break
            if tspan is None:
                mh = HHMM_RE.search(sub)
                if mh:
                    tspan = (mh.start(), mh.end())
        if tspan:
            spans.append(tspan)
        topic = make_topic(sub, spans)
        key = topic_key(topic)
        appt = [x for x in toks if not x["narrative"]]
        narr = [x for x in toks if x["narrative"]]
        ref = day
        if narr:
            # narrative date (e.g. "周一说") anchors the appointment token
            n0 = narr[0]
            nd = resolve_date(n0, day) if n0["kind"] not in ("yearly", "weekly", "monthly") else _next_recurring(n0["kind"], n0["data"], day)
            if nd:
                ref = nd
        if role == "assistant":
            self._feed_assistant(turn_no, day, sub, toks, appt, tm, topic, key, spans)
            return
        if is_question:
            self.diag["question_skipped"] += 1
            return
        if HYP_RE.match(sub):
            self.diag["hypothetical_skipped"] += 1
            return
        if re.search(r"没有待办|没什么事|没事|不用了", sub) and not FUTURE_RE.search(sub):
            self.diag["negation_skipped"] += 1
            return

        # ---- action words (cancel / resched / done / reminder-off)
        act = None
        if REMIND_OFF_RE.search(sub):
            act = "remind_off"
        elif CANCEL_RE.search(sub):
            act = "cancel"
        elif RESCHED_RE.search(sub):
            act = "resched"
        elif DONE_RE.search(sub) and not appt:
            act = "done"
        if act:
            d0 = resolve_date(appt[-1], ref) if appt else None
            clean = re.sub(r"[。！!？?，,、 ]", "", _strip_spans(sub, spans))
            for pattern in (REMIND_OFF_RE, CANCEL_RE, RESCHED_RE, DONE_RE):
                clean = pattern.sub("", clean)
            clean = re.sub(r"^(?:我|你|请|把|这次|先|帮我|的)+|[了吧啊呀]+$", "", clean)
            if act == "done" and not clean:
                m = re.fullmatch(r"(.{2,12}?)(?:回来了|回来了啊|办好了)", self._prior_clause)
                if m:
                    clean = m[1]
            target = self._link(turn_no, topic_key(clean), d0,
                                implicit=not clean and act in ("resched","remind_off","cancel"),
                                resched=act == "resched")
            if act == "resched" and not d0 and not tm:
                target = None
            if target is None:
                self.diag["action_no_target_" + act] += 1
                self.uncertain.append({"turn": turn_no, "role": role, "text": sub, "topic": topic,
                                       "reason": "action_no_target_" + act})
                return
            if act == "cancel":
                target["status"] = "cancelled"
            elif act == "done":
                target["status"] = "done"
            elif act == "remind_off":
                target["reminder_off"] = True
            elif act == "resched":
                nd = d0 or date.fromisoformat(target["event_date"])
                if tm:
                    target["time"], roll = _apply_time(tm, day, ref)
                    nd += timedelta(days=roll)
                target["event_date"] = nd.isoformat()
            self._attach_quote(target, role, turn_no, sub)
            self.diag["action_" + act] += 1
            return

        # ---- prep / reminder clause (no own date token, or no event content)
        has_content = bool(PLAN_CUE.search(sub) or key)
        prep_hit = any(c in sub for c in PREP_CUES)
        remind_hit = any(c in sub for c in REMIND_CUES)
        if prep_hit or remind_hit:
            # a reminder/prep sentence that also has its own date+plan content is an event
            core = REMIND_WORDS.sub("", sub)
            strong = bool(STRONG_EVENT_RE.search(core))
            if not (appt and has_content and not remind_hit):
                # target: recent open future event (prefer one whose topic overlaps)
                # Only short, explicitly deictic requests can borrow a recent target.
                # A named unrelated target must not silently fall back.
                generic = bool(re.fullmatch(
                    r"(?:到时候|你|请|记得|提前|我|一下|一声|别忘了|别忘|提醒|叫我|前一天|晚上|一晚|别熬夜|带身份证|别空着肚子去|出门前|别迟到|别让我临了打退堂鼓|别前一晚熬夜|也|让我提前[一二三四五六七八九十0-9]+分钟到|[。！! ])+",
                    _strip_spans(sub, spans)))
                target = self._link(turn_no, key, resolve_date(appt[-1], ref) if appt else self._thread_day,
                                    self._thread_clock,
                                    implicit=generic)
                if target is None:
                    self.uncertain.append({"turn": turn_no, "role": role, "text": sub, "topic": topic,
                                           "reason": "prep_without_event"})
                    self.diag["prep_without_event"] += 1
                    return
                if prep_hit:
                    target["prep_cues"].append({"turn": turn_no, "role": role, "text": sub[:120]})
                if remind_hit:
                    target["reminder_quotes"].append({"turn": turn_no, "role": role, "text": sub[:120]})
                self._attach_quote(target, role, turn_no, sub)
                self.diag["prep_or_reminder_attached"] += 1
                if not (appt and (not remind_hit or strong)):
                    return

        # ---- recurring / yearly / monthly
        rec_tok = next((x for x in appt if x["kind"] in ("weekly", "yearly", "monthly")), None)
        if rec_tok:
            if rec_tok["kind"] == "weekly":
                eff = day
                nd = _next_recurring("weekly", rec_tok["data"], eff)
                anchor = {"weekday": rec_tok["data"]["wd"]}
            elif rec_tok["kind"] == "yearly":
                eff = day
                nd = _next_recurring("yearly", rec_tok["data"], day)
                anchor = {"month": rec_tok["data"]["m"], "day": rec_tok["data"]["d"]}
            else:
                eff = day
                nd = _next_recurring("monthly", rec_tok["data"], day)
                anchor = {"day": rec_tok["data"]["d"]}
            hh = _apply_time(tm, day, ref)[0] if tm else None
            if nd is None:
                self.diag["invalid_recurring"] += 1
                return
            ev = self._new(kind="recurring", period=rec_tok["kind"], anchor=anchor,
                           event_date=nd.isoformat(), effective_date=eff.isoformat(),
                           time=hh, topic=topic or rec_tok["kind"], key=key,
                           current_turn=turn_no, source_time=None,
                           source_date=day.isoformat())
            self._attach_quote(ev, role, turn_no, sub)
            self._add(ev)
            self.diag["event_recurring"] += 1
            return

        # ---- date fact: birthday / anniversary (no explicit repeat -> stays a fact)
        if DATE_FACT_RE.search(sub) and appt:
            t0 = appt[-1]
            d0 = resolve_date(t0, ref)
            m, dd = None, None
            if t0["kind"] == "md":
                m, dd = t0["data"]["m"], t0["data"]["d"]
            elif t0["kind"] == "dom_month":
                mm = {"这个月": 0, "本月": 0, "这月": 0, "下个月": 1, "下月": 1, "上个月": -1, "上月": -1}[t0["data"]["word"]]
                m = ref.month + mm
                dd = t0["data"]["d"]
                if m > 12:
                    m -= 12
                elif m < 1:
                    m += 12
            elif t0["kind"] == "dom":
                m, dd = ref.month, t0["data"]["d"]
            elif t0["kind"] == "md":
                pass
            if d0 is None or m is None:
                # "她生日是二月二十六号" has no month context? P_MD handles it
                self.diag["fact_unresolved"] += 1
                return
            hh = _apply_time(tm, day, ref)[0] if tm else None
            ev = self._new(kind="date_fact", period=None, anchor={"month": m, "day": dd},
                           event_date=d0.isoformat(), effective_date=day.isoformat(),
                           time=hh, topic=topic or "生日", key=key or topic_key("生日"), current_turn=turn_no,
                           source_date=day.isoformat())
            self._attach_quote(ev, role, turn_no, sub)
            self._add(ev)
            self.diag["event_fact"] += 1
            return

        # ---- ordinary plan
        if appt:
            t0 = appt[-1]
            d0 = resolve_date(t0, ref)
            if d0 is None:
                self.uncertain.append({"turn": turn_no, "role": role, "text": sub, "topic": topic,
                                       "reason": "date_unresolved"})
                self.diag["date_unresolved"] += 1
                return
            if d0 == day and re.search(r"发了|收了|看了|见了|去了|发来|收到",sub) and not FUTURE_RE.search(sub):
                self.diag["past_skipped"] += 1
                return
            if d0 == day and not FUTURE_RE.search(sub) and not PLAN_CUE.search(sub):
                # "今天好累" / "今天我出门啦": a same-day comment, not an appointment
                self.diag["comment_skipped"] += 1
                return
            if PAST_RE.search(sub) and not FUTURE_RE.search(sub):
                self.diag["past_skipped"] += 1
                return
            hh, roll = _apply_time(tm, day, ref)
            ed = d0 + timedelta(days=roll) if roll else d0
            # A time-only restatement must identify one existing appointment.
            if hh and not key:
                same_slot = [e for e in self._open_events()
                             if e["kind"] == "plan" and e["event_date"] == ed.isoformat()
                             and e["time"] == hh and e["proposed_by"] == "user"]
                if len(same_slot) != 1:
                    self.uncertain.append({"turn": turn_no, "role": role, "text": sub,
                                           "reason": "bare_time_unresolved"})
                    self._thread_day, self._thread_clock = ed, hh
                    return
                ev = same_slot[0]
                # A preceding subject fragment must agree with the existing topic.
                prev = re.fullmatch(r"(?:那个|这个|关于)(.{2,12})", self._prior_clause)
                if prev and prev[1] not in ev["topic"]:
                    self._thread_day, self._thread_clock = None, None
                    return
                self._thread_day, self._thread_clock = ed, hh
                self._attach_quote(ev, role, turn_no, sub)
                return
            self._thread_day, self._thread_clock = ed, hh
            ev = self._find_match(key, ed.isoformat(), clock=hh)
            if ev is None:
                ev = self._new(event_date=ed.isoformat(), effective_date=day.isoformat(),
                               time=hh, topic=topic or sub[:20], key=key, current_turn=turn_no,
                               source_date=day.isoformat())
                self._add(ev)
                self.diag["event_plan"] += 1
            else:
                ev["event_date"] = ed.isoformat()
                if hh:
                    ev["time"] = hh
                if topic and (not ev["topic"] or len(topic) > len(ev["topic"])):
                    ev["topic"] = topic[:32]
                self.diag["event_merged"] += 1
            self._attach_quote(ev, role, turn_no, sub)
            return

        # ---- no date token: time-only follow-up, or reminder/prep handled above,
        #      or plan content needing a date context from the same turn
        if tm and not has_content:
            cands = self._recent_open(cur_turn=turn_no, n_turns=2)
            if len(cands) == 1 and cands[0]["kind"]=="plan":
                hh, roll = _apply_time(tm, day, ref)
                ev = cands[-1]
                ev["time"] = hh
                if roll:
                    d = date.fromisoformat(ev["event_date"])
                    ev["event_date"] = (d + timedelta(days=roll)).isoformat()
                self._attach_quote(ev, role, turn_no, sub)
                self.diag["time_attached"] += 1
            return
        if has_content and not appt:
            self.diag["plan_no_date_skipped"] += 1

    def _feed_assistant(self, turn_no, day, sub, toks, appt, tm, topic, key, spans):
        if _is_question(sub) or HYP_RE.match(sub):
            self.diag["assistant_question_skipped"] += 1
            return
        prep_hit = any(c in sub for c in PREP_CUES)
        remind_hit = any(c in sub for c in REMIND_CUES)
        # assistant promise / reminder agreement about an owner event
        if (prep_hit or remind_hit) and not appt:
            ev = self._link(turn_no, key, implicit=bool(re.fullmatch(
                r"(?:到时候|我|提前|提醒|你|别忘|空肚子|和|熬夜|这两样|记得|一声|一下|[。！! ])+", sub)))
            if ev is not None:
                ev["assistant_promises"].append({"turn": turn_no, "role": "assistant", "text": sub[:120]})
                self._attach_quote(ev, "assistant", turn_no, sub)
                self.diag["assistant_promise"] += 1
            return
        if appt:
            t0 = appt[-1]
            d0 = resolve_date(t0, ref=day if not any(x["narrative"] for x in toks) else resolve_date([x for x in toks if x["narrative"]][0], day))
            if d0 is None:
                return
            hh, roll = _apply_time(tm, day, day)
            ed = d0 + timedelta(days=roll) if roll else d0
            if PAST_RE.search(sub) and not FUTURE_RE.search(sub):
                self.diag["assistant_past_skipped"] += 1
                return
            ev = self._new(event_date=ed.isoformat(), effective_date=day.isoformat(), time=hh,
                           topic=topic or sub[:20], key=key, current_turn=turn_no,
                           source_date=day.isoformat())
            self.proposals.append({"turn": turn_no, "quote": sub, "event": ev})
            self.diag["assistant_proposal"] += 1


def _apply_time(tm, day, ref):
    """Return (HH:MM or None, roll_days).  Evening 12点半 rolls past midnight."""
    if not tm:
        return None, 0
    h, mm, period, raw = tm
    if period is None:
        # "今晚十二点半" — period may sit before the clock
        for p in ("今晚", "明晚", "晚上", "夜里"):
            if p in raw or p in "":
                pass
    h2 = _apply_period(h, period)
    roll = 0
    if period in ("今晚", "明晚", "晚上", "夜里", "傍晚") and h == 12:
        h2, roll = 0, 1
    if period in AFTERNOON and h == 12 and period not in ("中午",):
        h2, roll = 0, 1
    if period in MIDNIGHT and h == 12:
        h2, roll = 0, 0
    return f"{h2:02d}:{mm:02d}", roll


def build_events(turns, now_iso):
    st = EventStore(now_iso)
    st.feed(turns)
    events = st.events
    return {"events": events, "uncertain": st.uncertain, "proposals": st.proposals,
            "diagnostics": dict(st.diag), "now": now_iso,
            "today": st.today.isoformat()}


if __name__ == "__main__":
    print("event view v4 module; run p1_e5_test.py")

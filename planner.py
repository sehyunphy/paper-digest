#!/usr/bin/env python3
"""
To-do list written by email, scored by Claude, shown in the daily digest and on the homepage.

The list is private: it lives in todo.json in a private repository, never in this one. This repository and
its Actions logs are public, so nothing here may log task text, message text or addresses.

    python planner.py poll    read new messages sent to the +todo address and update the list
"""

from __future__ import annotations

import argparse
import base64
import email
import email.policy
import hashlib
import imaplib
import json
import logging
import os
import re
import sys
from datetime import date, datetime, timedelta
from email.utils import parseaddr, parsedate_to_datetime
from html import escape
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

from topics import load_config

API = "https://api.github.com/repos/"
FORM_START, FORM_END = "New things to do", "End of form"
MAX_FAILS = 5  # a message that cannot be processed this often is reported in the next digest
MAX_TEXT = 12000
SHOWN = 12

log = logging.getLogger("planner")


# ── Private storage ──────────────────────────
class Store:
    def __init__(self, repo: str, token: str, path: str = "todo.json"):
        self.base, self.path = API + repo, path
        self.headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}

    def call(self, method: str, path: str = "", **kw):
        return requests.request(method, self.base + path, headers=self.headers, timeout=30, **kw)

    def check_private(self) -> None:
        r = self.call("GET")
        r.raise_for_status()
        if r.json().get("private") is not True:
            raise RuntimeError("The to-do repository is not private")

    def read(self) -> tuple[dict, str | None]:
        r = self.call("GET", f"/contents/{self.path}")
        if r.status_code == 404:
            return blank(), None
        r.raise_for_status()
        f = r.json()
        return {**blank(), **json.loads(base64.b64decode(f["content"]))}, f["sha"]

    def update(self, change) -> dict:
        """Read, change, write. Starts over when someone else wrote in between."""
        for _ in range(4):
            data, sha = self.read()
            if not change(data):
                return data
            body = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
            r = self.call(
                "PUT",
                f"/contents/{self.path}",
                json={
                    "message": "Update to-do list",
                    "content": base64.b64encode(body.encode()).decode(),
                    **({"sha": sha} if sha else {}),
                },
            )
            if r.status_code in (409, 422):
                continue
            r.raise_for_status()
            return data
        raise RuntimeError("The to-do list kept changing")


def blank() -> dict:
    return {
        "version": 1, "next_id": 1, "context": "", "tasks": [], "events": [], "suggestions": [],
        "reviewed": "", "mail": {}, "notes": [], "updated": "",
    }


def store(cfg: dict) -> Store | None:
    p = cfg.get("planner") or {}
    token = os.environ.get("PLANNER_TOKEN", "")
    return Store(p["repo"], token) if p.get("enabled") and p.get("repo") and token else None


def inbox(cfg: dict) -> str:
    """Messages go to the sending account with a +todo tag, so they are easy to tell apart."""
    name, _, host = (cfg["email"].get("from") or os.environ["SMTP_USER"]).partition("@")
    return f"{name}+todo@{host}"


# ── Reading messages ─────────────────────────
def authentic(msg, labels: str, allowed: set[str]) -> bool:
    """Only your own addresses count, and only when Gmail confirmed the sender is real."""
    addr = parseaddr(str(msg.get("From", "")))[1].lower()
    if addr not in allowed:
        return False
    if '"\\\\Sent"' in labels or "\\Sent" in labels:  # written in this account
        return True
    checks = [str(h) for h in msg.get_all("Authentication-Results", [])]
    if not checks or not checks[0].strip().lower().startswith("mx.google.com"):
        return False
    m = re.search(r"dmarc=pass\b[^;]*header\.from=([\w.-]+)", checks[0], re.I | re.S)
    domain = addr.split("@")[1]
    return bool(m) and (domain == m[1].lower() or domain.endswith("." + m[1].lower()))


def message_text(msg) -> str:
    """What you wrote: the text above the quoted message, plus a form filled in inside the quote."""
    part = msg.get_body(("plain", "html"))
    if part is None:
        return ""
    text = part.get_content()
    if part.get_content_type() == "text/html":
        text = BeautifulSoup(text, "html.parser").get_text("\n")
    lines = [re.sub(r"^[>\s]+", "", x).rstrip() for x in text.replace("\r", "").split("\n")]
    header = re.compile(r"^(On .+wrote:|From: .+|-+ ?Original Message ?-+|_{10,}|보낸 사람: ?.+|.+(작성|썼습니다):)$", re.I)
    cut = next((i for i, x in enumerate(lines) if header.match(x)), len(lines))
    own, quoted = "\n".join(lines[:cut]), "\n".join(lines[cut:])
    m = re.search(rf"^{FORM_START}.*?(?=^{FORM_END})", quoted, re.S | re.M)
    if m:
        own += "\n" + m[0]
    return re.sub(r"\n{3,}", "\n\n", own).strip()[:MAX_TEXT]


def is_empty(text: str) -> bool:
    """True for a form sent back without anything filled in."""
    for x in text.splitlines():
        x = x.strip()
        if x and not re.fullmatch(rf"\d+\.?[\s_]*|#\d+ .*:[\s_]*|{FORM_START}.*|Progress \(.*|{FORM_END}.*|_+", x):
            return False
    return True


def fetch_messages(cfg: dict, seen) -> list[dict]:
    user, password = os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"]
    host = (cfg.get("planner") or {}).get("imap_host", "imap.gmail.com")
    allowed = {a.lower() for a in [*cfg["email"]["to"], cfg["email"].get("from") or user, user]}
    tz = ZoneInfo(cfg.get("timezone", "America/Chicago"))
    out = []
    with imaplib.IMAP4_SSL(host, timeout=60) as box:
        box.login(user, password)
        folders = [f.decode(errors="replace") for f in box.list()[1] if f]
        everything = next((f for f in folders if "\\All" in f), None)
        name = re.search(r'("(?:[^"\\]|\\.)*"|\S+)$', everything)[1] if everything else "INBOX"
        box.select(name, readonly=True)  # the mailbox itself is never changed
        ids = box.uid("SEARCH", "X-GM-RAW", f'"to:{inbox(cfg)} newer_than:7d"')[1][0].split()
        for uid in ids:
            data = next((d for d in box.uid("FETCH", uid, "(X-GM-LABELS BODY.PEEK[]<0.500000>)")[1] if isinstance(d, tuple)), None)
            if not data:
                continue
            msg = email.message_from_bytes(data[1], policy=email.policy.default)
            key = hashlib.sha256((str(msg.get("Message-ID", "")) or uid.decode()).encode()).hexdigest()[:16]
            if key in seen:
                continue
            try:
                when = parsedate_to_datetime(str(msg["Date"])).astimezone(tz)
            except (TypeError, ValueError):
                when = datetime.now(tz)
            ok = authentic(msg, data[0].decode(errors="replace"), allowed)
            out.append({"key": key, "when": when, "ok": ok, "text": message_text(msg) if ok else ""})
    return sorted(out, key=lambda m: m["when"])


# ── Claude ───────────────────────────────────
def obj(**props) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


def arr(item: dict) -> dict:
    return {"type": "array", "items": item}


STR, INT, BOOL = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
CHANGES = obj(
    new=arr(obj(title=STR, tag=STR, due=STR, log=STR, progress=INT, next=STR)),
    updates=arr(obj(id=INT, log=STR, progress=INT, stated=BOOL, reason=STR, next=STR, due=STR, title=STR)),
    events=arr(obj(date=STR, title=STR)),
    remove=arr(INT),
    unclear=arr(STR),
)
REVIEW = obj(
    updates=arr(obj(id=INT, progress=INT, reason=STR, next=STR)),
    suggestions=arr(obj(title=STR, why=STR)),
)
SCALE = (
    "Progress is 0-100 for the whole task: 0 not started, 25 set up or first pass, 50 main work half done, "
    "75 results in hand with checking or writing left, 100 finished. Judge only from what is written. "
    "Reading one of several papers or attending one session is not finishing the task."
)


def ask(client, cfg: dict, system: str, payload: dict, schema: dict) -> dict:
    resp = client.messages.create(
        model=(cfg.get("claude") or {}).get("summary_model", "claude-sonnet-5-6"),
        max_tokens=12000,
        system=system,
        messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
    )
    if resp.stop_reason != "end_turn":
        raise RuntimeError(f"Claude stopped early: {resp.stop_reason}")
    return json.loads(next(b.text for b in resp.content if b.type == "text"))


def brief(t: dict) -> dict:
    return {k: t[k] for k in ("id", "title", "tag", "due", "progress", "by", "created", "next")} | {
        "done": t["done"], "log": [f'{x["date"]}: {x["text"]}' for x in t["log"][-8:]],
    }


def short(value, n: int) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:n]


def day(value) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        return ""


def pct(n) -> int:
    return max(0, min(100, int(n)))


def set_progress(t: dict, value: int, by: str, reason: str, today: str) -> None:
    t.update(progress=pct(value), by=by, reason=short(reason, 300))
    t["done"] = (t["done"] or today) if t["progress"] == 100 else ""


def add_task(data: dict, today: str, title: str, tag="", due="", next="") -> dict | None:
    title = short(title, 200)
    same = lambda t: not t["done"] and t["title"].casefold() == title.casefold()
    if not title or any(same(t) for t in data["tasks"]):
        return None
    t = {
        "id": data["next_id"], "title": title, "tag": short(tag, 30).strip("[]"), "due": day(due), "created": today,
        "progress": 0, "by": "", "reason": "", "next": short(next, 200), "done": "", "log": [],
    }
    data["next_id"] += 1
    data["tasks"].append(t)
    return t


def apply_message(data: dict, client, cfg: dict, text: str, today: str) -> None:
    r = ask(
        client,
        cfg,
        "You keep one researcher's to-do list. They sent a message with new things to do, what they got done, or both, "
        "often as a form with numbered blanks and lines like '#12 title: what I did'. Turn it into changes.\n"
        "- new: one entry per new thing to do. Keep their wording and language, without the list number. A leading "
        "[Tag] goes in tag. If it matches an open task, update that task instead. If they report finished work that "
        "matches no task, add it with its log and progress.\n"
        "- updates: progress on listed tasks by id. log is what they did, in their words, lightly tidied ('' if they "
        "gave only a number). stated is true only when they gave the percentage or said it is finished, and then "
        "progress is exactly that. Otherwise estimate progress from the whole log. Use progress -1 when nothing about "
        "progress was said. reason is one short English sentence explaining an estimate. next is one concrete next "
        "step in English, or ''. due and title only when they changed them, else ''.\n"
        "- events: dated appointments or deadlines that are not work items. Dates are YYYY-MM-DD, the next such date "
        "when no year is given.\n"
        "- remove: ids they asked to drop. unclear: lines you could not place, quoted.\n"
        f"Ignore empty blanks, signatures and quoted mail. {SCALE} Today is {today}.",
        {"about": data["context"], "tasks": [brief(t) for t in data["tasks"] if not t["done"] or t["done"] >= ago(today, 7)], "message": text},
        CHANGES,
    )
    by_id = {t["id"]: t for t in data["tasks"]}
    for n in r["new"][:30]:
        t = add_task(data, today, n["title"], n["tag"], n["due"], n["next"])
        if t and n["log"]:
            t["log"].append({"date": today, "text": short(n["log"], 600), "progress": pct(n["progress"])})
        if t and n["progress"] > 0:
            set_progress(t, n["progress"], "ai", "", today)
    for u in r["updates"]:
        t = by_id.get(u["id"])
        if not t:
            data["notes"].append(f'No task #{u["id"]} on the list.')
            continue
        if u["title"]:
            t["title"] = short(u["title"], 200)
        t["due"] = day(u["due"]) or t["due"]
        t["next"] = short(u["next"], 200) or t["next"]
        if u["progress"] >= 0:
            # "Set by you" needs the number (or a word for finished) to really be in the message
            stated = u["stated"] and (u["progress"] == 100 or re.search(rf"(?<!\d){u['progress']}(?!\d)", text))
            set_progress(t, u["progress"], "you" if stated else "ai", "" if stated else u["reason"], today)
        if u["log"]:
            t["log"].append({"date": today, "text": short(u["log"], 600), "progress": t["progress"]})
    for e in r["events"]:
        item = {"date": day(e["date"]), "title": short(e["title"], 200)}
        if item["date"] and item["title"] and item not in data["events"]:
            data["events"].append(item)
    gone = set(r["remove"])
    data["tasks"] = [t for t in data["tasks"] if t["id"] not in gone]
    data["notes"] += [f"Not understood: {short(x, 200)}" for x in r["unclear"][:5]]


def ago(today: str, days: int) -> str:
    return (date.fromisoformat(today) - timedelta(days=days)).isoformat()


def take_in(data: dict, client, cfg: dict, messages: list[dict]) -> bool:
    changed = False
    for m in messages:
        state = data["mail"].get(m["key"], 0)
        if state == "done" or (isinstance(state, int) and state >= MAX_FAILS):
            continue
        changed = True
        today = m["when"].date().isoformat()
        if not m["ok"]:
            data["notes"].append(f"A message on {today} was ignored because its sender could not be verified.")
        elif not is_empty(m["text"]):
            before = json.dumps(data, ensure_ascii=False)
            try:
                apply_message(data, client, cfg, m["text"], today)
            except Exception as e:
                log.warning("A message could not be processed: %s", type(e).__name__)
                data.clear()
                data.update(json.loads(before))
                data["mail"][m["key"]] = state + 1
                if state + 1 >= MAX_FAILS:
                    data["notes"].append(f"Your message from {today} could not be read. Please send it again.")
                continue
        data["mail"][m["key"]] = "done"
        data["updated"] = m["when"].isoformat(timespec="minutes")
    data["mail"] = dict(list(data["mail"].items())[-300:])
    return changed


def poll(client, cfg: dict, st: Store) -> dict:
    st.check_private()
    data, _ = st.read()
    finished = {k for k, v in data["mail"].items() if v == "done" or v >= MAX_FAILS}
    messages = fetch_messages(cfg, finished)
    log.info("%d new message(s)", len(messages))
    return st.update(lambda d: take_in(d, client, cfg, messages)) if messages else data


def review(data: dict, client, cfg: dict, today: str) -> bool:
    """Once a day: re-score progress from the logs and recommend what to do next."""
    if data["reviewed"] == today:
        return False
    data["tasks"] = [t for t in data["tasks"] if not t["done"] or t["done"] >= ago(today, 400)]
    data["events"] = [e for e in data["events"] if e["date"] >= ago(today, 30)]
    live = [t for t in data["tasks"] if not t["done"]]
    r = ask(
        client,
        cfg,
        "You review one researcher's to-do list each morning. Write in English.\n"
        "- updates: open tasks whose progress or next step should change given their log. next is one concrete step "
        "that could be done today. Leave out tasks that need no change. Tasks with no log keep their progress.\n"
        "- suggestions: 3 to 5 things worth doing next that are not on the list yet, most useful first, based on "
        "unfinished work, recent logs and upcoming dates. Start long lead items early. why is one short sentence "
        "naming the task, log entry or date it comes from. Never invent facts, results or deadlines.\n"
        f"{SCALE} Today is {today}.",
        {
            "about": data["context"],
            "open": [brief(t) for t in live],
            "finished_last_14_days": [brief(t) for t in data["tasks"] if t["done"] >= ago(today, 14)],
            "upcoming": [e for e in data["events"] if today <= e["date"]],
        },
        REVIEW,
    )
    by_id = {t["id"]: t for t in live}
    for u in r["updates"]:
        t = by_id.get(u["id"])
        if not t:
            continue
        t["next"] = short(u["next"], 200) or t["next"]
        # Your own number stands until you report something new, and only you can finish a task
        if t["log"] and t["by"] != "you" and 0 <= u["progress"] < 100 and u["progress"] != t["progress"]:
            set_progress(t, u["progress"], "ai", u["reason"], today)
    titles = {t["title"].casefold() for t in live}
    data["suggestions"] = [
        {"title": short(s["title"], 200), "why": short(s["why"], 300)}
        for s in r["suggestions"] if s["title"].casefold() not in titles
    ][:5]
    data["reviewed"] = today
    return True


def daily(client, cfg: dict, today: str, dry_run: bool = False) -> dict | None:
    """Called by paper_digest.py. A problem here never stops the rest of the digest."""
    try:
        st = store(cfg)
        if not st:
            return None
        problem = ""
        try:
            data = poll(client, cfg, st) if not dry_run else st.read()[0]
        except Exception as e:
            log.warning("Mail check failed: %s", type(e).__name__)
            problem = "New messages could not be checked this morning."
            st.check_private()
            data = st.read()[0]
        notes = list(data["notes"])
        try:
            if not dry_run:
                def change(d):
                    had = bool(d["notes"])
                    d["notes"] = []
                    return review(d, client, cfg, today) or had
                data = st.update(change)
        except Exception as e:
            log.warning("Daily review failed: %s", type(e).__name__)
        return {**data, "notes": notes + ([problem] if problem else []), "address": inbox(cfg)}
    except Exception as e:
        log.warning("To-do section skipped: %s", type(e).__name__)
        return None


# ── Email ────────────────────────────────────
def open_tasks(data: dict) -> list[dict]:
    return sorted((t for t in data["tasks"] if not t["done"]), key=lambda t: (t["due"] or "9999", t["created"], t["id"]))


def status(t: dict, today: str) -> tuple[str, bool]:
    """Short status line, and whether it needs attention."""
    now = date.fromisoformat(today)
    bits, late = [f'{t["progress"]}%'], False
    if t["by"]:
        bits.append("set by you" if t["by"] == "you" else "AI estimate")
    if t["due"]:
        n = (date.fromisoformat(t["due"]) - now).days
        bits.append(f"overdue by {-n}d" if n < 0 else "due today" if n == 0 else f"due in {n}d")
        late = n <= 3
    age = (now - date.fromisoformat(t["created"])).days
    if age > 0:
        bits.append(f"unfinished for {age}d")
    quiet = (now - date.fromisoformat(max([t["created"], *(x["date"] for x in t["log"])]))).days
    if quiet >= 5:
        bits.append(f"no update for {quiet}d")
        late = True
    return " · ".join(bits), late


def form_body(tasks: list[dict], first: str = "") -> str:
    head = f"{FORM_START}\n1. {first}\n2. \n3. \n\nProgress (write what you did, a percent, or done)\n"
    body = head
    for t in tasks:
        title = t["title"] if len(t["title"]) <= 38 else t["title"][:37] + "…"
        line = f'#{t["id"]} {title}: \n'
        if len(quote(body + line)) > 1700:  # mail apps cut long links
            break
        body += line
    return body + f"\n{FORM_END}\n"


def mailto(address: str, subject: str, body: str) -> str:
    return f"mailto:{address}?subject={quote(subject)}&body={quote(body.replace(chr(10), chr(13) + chr(10)))}"


def email_html(data: dict, today: str, home: str) -> str:
    from views import bar, href

    tasks = open_tasks(data)
    small = "font-size:12px;color:#617087"
    out = ['<section style="margin:20px 0;padding:16px;border:1px solid #dae1ed;border-radius:10px">']
    out.append(f'<b style="font-size:17px">Things to do</b> <span style="{small}">{len(tasks)} open</span>')
    for n in data["notes"]:
        out.append(f'<div style="font-size:13px;color:#934510;margin-top:6px">{escape(n)}</div>')
    finished = [t for t in data["tasks"] if t["done"] and t["done"] >= ago(today, 1)]
    if finished:
        out.append(f'<div style="font-size:13px;color:#2c7a4b;margin-top:8px">Done: {escape(", ".join(t["title"] for t in finished))}</div>')
    for t in tasks[:SHOWN]:
        line, late = status(t, today)
        tag = f'<span style="color:#5049d5">[{escape(t["tag"])}]</span> ' if t["tag"] else ""
        out.append(
            f'<div style="margin-top:14px;font-size:15px;line-height:1.45"><b>#{t["id"]}</b>　{tag}{escape(t["title"])}</div>'
            f'<div style="margin:3px 0;font-size:12px;color:{"#b4500f" if late else "#48546a"}">{bar(t["progress"]/100, True)}　{escape(line)}</div>'
        )
        for x in t["log"][-3:]:
            out.append(f'<div style="font-size:13px;color:#35455d;padding-left:14px">– {escape(x["date"][5:].replace("-", "/"))} {escape(x["text"])}</div>')
        if t["next"]:
            out.append(f'<div style="font-size:13px;color:#245dde;padding-left:14px">Next: {escape(t["next"])}</div>')
    if len(tasks) > SHOWN:  # every unfinished task is still listed, in one line each
        out.append(f'<div style="{small};margin-top:16px">Also unfinished</div>')
        for t in tasks[SHOWN:]:
            tag = f'[{t["tag"]}] ' if t["tag"] else ""
            out.append(f'<div style="font-size:13px;margin-top:3px">#{t["id"]} {escape(tag + t["title"])} <span style="{small}">{t["progress"]}%</span></div>')
    subject = f"To do {today}"
    button = mailto(data["address"], subject, form_body(tasks))
    out.append(
        '<div style="background:#f4f7fb;border-radius:8px;padding:12px 14px;margin-top:18px;font-size:14px;line-height:1.9">'
        f'<b>{FORM_START}</b><br>1. ______________________<br>2. ______________________<br>3. ______________________<br>'
        f'<a href="{escape(button)}" style="display:inline-block;background:#225cdb;color:#ffffff;text-decoration:none;border-radius:7px;padding:5px 14px;margin:6px 0">Write tasks and progress</a>'
        f'<div style="{small}">Opens a message with these blanks and your open tasks. You can also reply to this email.</div></div>'
    )
    if data["suggestions"]:
        out.append('<div style="margin-top:16px;font-size:14px"><b>Suggested next</b></div>')
        for s in data["suggestions"]:
            add = mailto(data["address"], subject, f'{FORM_START}\n1. {s["title"]}\n')
            out.append(f'<div style="font-size:14px;margin-top:6px">{escape(s["title"])}　{href(add, "+ Add")}<div style="{small}">{escape(s["why"])}</div></div>')
    soon = sorted((e for e in data["events"] if today <= e["date"] <= ago(today, -45)), key=lambda e: e["date"])
    if soon:
        out.append('<div style="margin-top:16px;font-size:14px"><b>Coming up</b></div>')
        for e in soon[:6]:
            n = (date.fromisoformat(e["date"]) - date.fromisoformat(today)).days
            out.append(f'<div style="font-size:13px;margin-top:4px">{escape(e["date"])} · {escape(e["title"])} <span style="{small}">{"today" if n == 0 else f"in {n}d"}</span></div>')
    if home:
        out.append(f'<p style="font-size:14px;margin:16px 0 0">{href(home, "Open the full list on the homepage")}</p>')
    return "".join(out) + "</section>"


def text_lines(data: dict, today: str) -> list[str]:
    tasks = open_tasks(data)
    return ["Things to do"] + [f'#{t["id"]} {t["title"]} · {status(t, today)[0]}' for t in tasks] + (
        ["Suggested next"] + [s["title"] for s in data["suggestions"]] if data["suggestions"] else []
    ) + [f'Write tasks and progress to {data["address"]}']


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cmd", choices=["poll"])
    parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    st = store(cfg)
    if not st:
        print("The planner is off, or the PLANNER_TOKEN secret is missing.")
        return 0
    import anthropic

    try:
        poll(anthropic.Anthropic(max_retries=3), cfg, st)
    except Exception as e:  # a traceback could show private text in the public log
        print(f"Failed: {type(e).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

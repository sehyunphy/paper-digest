import base64
import copy
import json
import os
import unittest
from datetime import datetime
from types import SimpleNamespace as NS
from unittest.mock import patch
from urllib.parse import unquote

import planner as p

CFG = {
    "email": {"to": ["me@uni.edu"], "from": "me@gmail.com"},
    "planner": {"enabled": True, "repo": "me/private"},
    "claude": {},
}
TODAY = "2026-12-28"


def claude(*replies, stop="end_turn"):
    queue = [json.dumps(r) for r in replies]
    calls = []

    def create(**kw):
        calls.append(kw)
        return NS(stop_reason=stop, content=[NS(type="text", text=queue.pop(0))])

    return NS(messages=NS(create=create), calls=calls)


def changes(**kw):
    return {"new": [], "updates": [], "events": [], "remove": [], "unclear": [], **kw}


def update(id, **kw):
    return {"id": id, "log": "", "progress": -1, "stated": False, "reason": "", "next": "", "due": "", "title": "", **kw}


def new(title, **kw):
    return {"title": title, "tag": "", "due": "", "log": "", "progress": 0, "next": "", **kw}


def listing(*titles, created="2026-12-20"):
    d = p.blank()
    for t in titles:
        p.add_task(d, created, t)
    return d


def mail(text, key="k1", ok=True):
    return {"key": key, "when": datetime(2026, 12, 28, 12), "ok": ok, "text": text}


def raw(sender="me@uni.edu", auth="mx.google.com; dmarc=pass (p=NONE) header.from=uni.edu", body="1. A\n", mid="<a@b>"):
    return (
        f"Authentication-Results: {auth}\r\nFrom: Me <{sender}>\r\nTo: me+todo@gmail.com\r\nMessage-ID: {mid}\r\n"
        f"Date: Mon, 28 Dec 2026 18:00:00 +0000\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}"
    ).encode()


class Github:
    """A tiny contents API that can report a conflicting write."""

    def __init__(self, data, conflicts=0, private=True):
        self.data, self.sha, self.conflicts, self.private = data, 1, conflicts, private

    def __call__(self, method, url, headers=None, timeout=None, json=None):
        import json as j

        def reply(code, body=None):
            def check():
                if code >= 400:
                    raise RuntimeError(code)

            return NS(status_code=code, json=lambda: body, raise_for_status=check)

        if not url.endswith("todo.json"):
            return reply(200, {"private": self.private})
        if method == "GET":
            return reply(200, {"content": base64.b64encode(j.dumps(self.data).encode()).decode(), "sha": str(self.sha)})
        if self.conflicts:
            self.conflicts -= 1
            p.add_task(self.data, TODAY, "Added elsewhere")
            self.sha += 1
            return reply(409)
        assert json["sha"] == str(self.sha)
        self.data, self.sha = j.loads(base64.b64decode(json["content"])), self.sha + 1
        return reply(200)


class Imap:
    def __init__(self, messages, labels='"\\\\Inbox"'):
        self.messages, self.labels = messages, labels

    def __call__(self, *a, **k):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def login(self, *a):
        pass

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\All \\HasNoChildren) "/" "[Gmail]/&yATMtLz0rQDVaA-"']

    def select(self, name, readonly=False):
        assert name == '"[Gmail]/&yATMtLz0rQDVaA-"' and readonly

    def uid(self, cmd, *args):
        if cmd == "SEARCH":
            assert args[1] == '"to:me+todo@gmail.com newer_than:7d"'
            return "OK", [b" ".join(str(i).encode() for i in range(len(self.messages)))]
        return "OK", [(f"1 (X-GM-LABELS ({self.labels}) UID 1 BODY[]<0> {{9}}".encode(), self.messages[int(args[0])]), b")"]


ENV = {"SMTP_USER": "me@gmail.com", "SMTP_PASSWORD": "x", "PLANNER_TOKEN": "t"}


class PlannerTest(unittest.TestCase):
    def fetch(self, *messages, seen=(), **kw):
        with patch.dict(os.environ, ENV), patch.object(p.imaplib, "IMAP4_SSL", Imap(messages, **kw)):
            return p.fetch_messages(CFG, set(seen))

    def test_only_verified_senders(self):
        self.assertTrue(self.fetch(raw())[0]["ok"])
        for bad in [
            raw(sender="other@uni.edu"),
            raw(auth="mx.google.com; dmarc=fail header.from=uni.edu"),
            raw(auth="mx.google.com; dmarc=pass header.from=evil.com"),
            raw(auth="evil.com; dmarc=pass header.from=uni.edu"),
        ]:
            m = self.fetch(bad)[0]
            self.assertFalse(m["ok"])
            self.assertEqual(m["text"], "")
        self.assertTrue(self.fetch(raw(sender="me@gmail.com", auth="x"), labels='"\\\\Sent"')[0]["ok"])

    def test_seen_messages_are_skipped(self):
        key = self.fetch(raw())[0]["key"]
        self.assertEqual(self.fetch(raw(), seen=[key]), [])

    def test_reply_drops_the_quoted_digest(self):
        body = "#1 A: read half\n\nOn Mon, Dec 28, 2026 at 9:00 AM Me <me@gmail.com> wrote:\n> New things to do\n> 1. ______\n> #2 B 0%\n"
        self.assertEqual(self.fetch(raw(body=body))[0]["text"], "#1 A: read half")

    def test_filled_form_round_trip(self):
        d = listing("A", "B")
        form = p.form_body(p.open_tasks(d))
        self.assertTrue(p.is_empty(form))
        self.assertTrue(p.is_empty(form.replace("1. ", "1. ____")))
        self.assertFalse(p.is_empty(form.replace("#1 A: ", "#1 A: 40%")))
        self.assertFalse(p.is_empty(form.replace("2. ", "2. Buy tape")))
        link = p.mailto("me+todo@gmail.com", "To do", form)
        self.assertIn("#2 B: ", unquote(link))

    def test_form_link_stays_short(self):
        d = listing(*[f"데이터 분석 과제 번호 {i} with a rather long title that goes on" for i in range(40)])
        self.assertLess(len(p.mailto("me+todo@gmail.com", "To do", p.form_body(p.open_tasks(d)))), 2100)

    def test_message_becomes_tasks_and_sub_items(self):
        d = listing("Bi2212 review", "COMSOL")
        reply = changes(
            new=[new("Order tape", tag="[Lab]", due="2027-01-05"), new("comsol")],
            updates=[
                update(1, log="Read 2 of 4 papers", progress=45, reason="Half read"),
                update(2, progress=70, stated=True),
                update(99, progress=10),
            ],
            events=[{"date": "2027-02-10", "title": "Proposal"}, {"date": "soon", "title": "bad"}],
            unclear=["???"],
        )
        p.take_in(d, claude(reply), CFG, [mail("read 2 of 4 papers, #2 70%")])
        a, b, c = d["tasks"]
        self.assertEqual((a["progress"], a["by"], a["log"][0]["text"]), (45, "ai", "Read 2 of 4 papers"))
        self.assertEqual((b["progress"], b["by"]), (70, "you"))
        self.assertEqual((c["title"], c["tag"], c["due"]), ("Order tape", "Lab", "2027-01-05"))
        self.assertEqual(d["events"], [{"date": "2027-02-10", "title": "Proposal"}])
        self.assertEqual(len(d["notes"]), 2)

    def test_number_not_in_the_message_is_an_estimate(self):
        d = listing("A")
        p.take_in(d, claude(changes(updates=[update(1, progress=60, stated=True)])), CFG, [mail("worked on A, 160 spectra")])
        self.assertEqual(d["tasks"][0]["by"], "ai")

    def test_done_and_reopened(self):
        d = listing("A")
        p.take_in(d, claude(changes(updates=[update(1, progress=100, stated=True)])), CFG, [mail("#1 done")])
        self.assertEqual(d["tasks"][0]["done"], TODAY)
        p.take_in(d, claude(changes(updates=[update(1, progress=80, stated=True)])), CFG, [mail("#1 80%", "k2")])
        self.assertEqual(d["tasks"][0]["done"], "")

    def test_same_message_counts_once(self):
        d = listing()
        c = claude(changes(new=[new("A")]))
        self.assertTrue(p.take_in(d, c, CFG, [mail("1. A")]))
        self.assertFalse(p.take_in(d, c, CFG, [mail("1. A")]))
        self.assertEqual(len(c.calls), 1)

    def test_failed_message_is_retried_then_reported(self):
        d = listing("A")
        for i in range(p.MAX_FAILS):
            with self.assertLogs("planner"):
                p.take_in(d, claude(changes(), stop="max_tokens"), CFG, [mail("#1 half")])
            self.assertEqual(len(d["tasks"]), 1)
        self.assertEqual(len(d["notes"]), 1)
        self.assertFalse(p.take_in(d, None, CFG, [mail("#1 half")]))

    def test_unverified_and_empty_never_reach_claude(self):
        d = listing()
        p.take_in(d, None, CFG, [mail("", ok=False), mail("1. \n2. \n", "k2")])
        self.assertEqual(len(d["notes"]), 1)

    def test_conflicting_write_starts_over(self):
        gh = Github(listing("A"), conflicts=1)
        with patch.object(p.requests, "request", gh):
            p.Store("me/private", "t").update(lambda d: p.add_task(d, TODAY, "Mine") is not None)
        self.assertEqual([t["title"] for t in gh.data["tasks"]], ["A", "Added elsewhere", "Mine"])
        self.assertEqual([t["id"] for t in gh.data["tasks"]], [1, 2, 3])

    def test_review(self):
        d = listing("Mine", "Theirs", "Quiet")
        for i, by in ((0, "you"), (1, "ai")):
            p.set_progress(d["tasks"][i], 40, by, "", TODAY)
            d["tasks"][i]["log"].append({"date": TODAY, "text": "x", "progress": 40})
        ups = [{"id": i, "progress": 100 if i == 3 else 55, "reason": "r", "next": "step"} for i in (1, 2, 3)]
        r = {"updates": ups, "suggestions": [{"title": "Quiet", "why": ""}, {"title": "Book the lab", "why": "w"}]}
        self.assertTrue(p.review(d, claude(r), CFG, TODAY))
        self.assertEqual([t["progress"] for t in d["tasks"]], [40, 55, 0])
        self.assertEqual([s["title"] for s in d["suggestions"]], ["Book the lab"])
        self.assertFalse(p.review(d, None, CFG, TODAY))

    def test_daily_run(self):
        gh = Github(listing("Old task"))
        c = claude(changes(new=[new("Fresh")]), {"updates": [], "suggestions": [{"title": "S", "why": "W"}]})
        with patch.dict(os.environ, ENV), patch.object(p.requests, "request", gh), patch.object(
            p.imaplib, "IMAP4_SSL", Imap([raw(body="1. Fresh")])
        ):
            d = p.daily(c, CFG, TODAY)
        self.assertEqual([t["title"] for t in gh.data["tasks"]], ["Old task", "Fresh"])
        html = p.email_html(d, TODAY, "https://x/#todo")
        for s in ("Old task", "unfinished for 8d", "Fresh", "+ Add", "mailto:me+todo@gmail.com"):
            self.assertIn(s, html)

    def test_daily_never_breaks_the_digest(self):
        with patch.dict(os.environ, {**ENV, "PLANNER_TOKEN": ""}):
            self.assertIsNone(p.daily(None, CFG, TODAY))
        with patch.dict(os.environ, ENV), self.assertLogs("planner"):
            with patch.object(p.requests, "request", Github(listing("A"), private=False)):
                self.assertIsNone(p.daily(None, CFG, TODAY))
            with patch.object(p.requests, "request", Github(listing("A"))), patch.object(
                p.imaplib, "IMAP4_SSL", side_effect=OSError
            ):
                d = p.daily(claude({"updates": [], "suggestions": []}), CFG, TODAY)
        self.assertIn("could not be checked", d["notes"][0])

    def test_logs_hold_no_private_text(self):
        gh = Github(listing("SECRET-TASK"))
        with patch.dict(os.environ, ENV), patch.object(p.requests, "request", gh), patch.object(
            p.imaplib, "IMAP4_SSL", Imap([raw(body="SECRET-MAIL")])
        ), self.assertLogs("planner", "INFO") as logs:
            p.daily(claude(changes(), stop="max_tokens"), CFG, TODAY)
        self.assertNotIn("SECRET", "".join(logs.output))
        self.assertNotIn("@", "".join(logs.output))

    def test_every_unfinished_task_is_listed_and_escaped(self):
        d = {**listing(*[f"Task <{i}>" for i in range(20)]), "address": "me+todo@gmail.com"}
        html = p.email_html(d, TODAY, "")
        for i in range(20):
            self.assertIn(f"Task &lt;{i}&gt;", html)
        self.assertNotIn("Task <", html)


if __name__ == "__main__":
    unittest.main()

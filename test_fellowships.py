import json, os, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import fellowships as f

TODAY = "2026-12-28"
URL = "https://example.org/award"


def page(**k):
    base = dict(
        is_program=True, name="Award", sponsor="S", amount="$1", opens="", deadline="2027-03-31",
        deadline_quote="Apply by March 31, 2027", eligibility="Graduate students", rolling=False, fit="eligible",
        fit_reason="", letters=2, letters_note="",
    )
    return {**base, **k}


def client(*replies):
    queue = list(replies)

    def create(**kw):
        r = queue.pop(0)
        if isinstance(r, NS):
            return r
        text = r if isinstance(r, str) else json.dumps(r)
        return NS(stop_reason="end_turn", content=[NS(type="text", text=text)])

    return NS(messages=NS(create=create), left=queue)


class Tests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        p = patch.multiple(f, PATH=root / "f.yaml", STATE=root / "s.json", PAGES=root / "pages")
        p.start()
        self.addCleanup(p.stop)

    def book(self, *programs, keywords=()):
        f.save(dict(profile="", keywords=list(keywords), dismissed=[], programs=[f.normalize(p) for p in programs]))
        return f.load()

    def rows(self, today=TODAY):
        return f.current(f.load(), f.load_state(), today)

    def test_rollover(self):
        self.book(
            dict(url=URL, deadline="2026-12-28", deadline_status="confirmed"),
            dict(url=URL + "/q", deadline="2026-11-30", deadline_status="confirmed", repeats=["02-28", "11-30"]),
            dict(url=URL + "/once", deadline="2026-11-30", deadline_status="confirmed", annual=False),
        )
        by = {p["url"]: p for p in self.rows()}
        self.assertEqual((by[URL]["days"], by[URL]["deadline_status"]), (0, "confirmed"))
        self.assertEqual((by[URL + "/q"]["deadline"], by[URL + "/q"]["deadline_status"]), ("2027-02-28", "confirmed"))
        self.assertTrue(by[URL + "/once"]["closed"])
        later = {p["url"]: p for p in self.rows("2026-12-29")}[URL]
        self.assertEqual((later["deadline"], later["deadline_status"]), ("2027-12-28", "estimated"))

    def test_dates_need_a_quote(self):
        text = "Apply by March 31, 2027. " * 20
        read = lambda **k: f.read_program(client(page(**k)), {}, "", URL, text, TODAY)
        self.assertEqual(read()["deadline_status"], "confirmed")
        self.assertIsNone(read(deadline_quote="Apply by April 1, 2027", deadline="2027-04-01")["deadline"])
        self.assertEqual(read(deadline="2028-03-31")["deadline_status"], "estimated")
        self.assertIsNone(read(letters=-1)["letters"])
        self.assertTrue(f.date_in_quote("2027-03-31", "마감: 2027년 3월 31일"))
        self.assertTrue(f.date_in_quote("2027-02-15", "due 15 February 2027"))
        self.assertFalse(f.date_in_quote("2027-03-03", "due March 31, 2027"))

    def test_daily_updates_only_when_the_page_changes(self):
        self.book(dict(url=URL, name="Award", deadline="2027-03-01", deadline_status="estimated"))
        with patch.object(f, "fetch_page", return_value="Deadline soon"):
            f.daily(client(), {}, TODAY, "u/r")  # no Claude call on the first visit
        with patch.object(f, "fetch_page", return_value="Apply by March 31, 2027"):
            row = f.daily(client(page()), {}, "2026-12-29", "u/r")[0]
            self.assertEqual((row["deadline"], row["deadline_status"]), ("2027-03-31", "confirmed"))
            self.assertEqual(row["change"]["from"], "2027-03-01")
            f.daily(client(), {}, "2026-12-30", "u/r")
        with patch.object(f, "fetch_page", side_effect=OSError):
            row = f.daily(client(), {}, "2026-12-31", "u/r")[0]
            self.assertTrue(row["unreadable"])
            self.assertEqual(row["deadline"], "2027-03-31")
        self.assertIn("2027-03-31", (f.PAGES / "fellowships.md").read_text(encoding="utf-8"))

    def test_weekly_search(self):
        self.book(keywords=["laser"])
        pause = NS(stop_reason="pause_turn", content=[])
        with patch.object(f, "fetch_page", return_value="Apply by March 31, 2027"):
            row = f.daily(client(pause, URL, page()), {}, TODAY, None)[0]
            self.assertTrue(row["is_new"])
            f.daily(client(), {}, "2026-12-30", None)
            f.daily(client(URL), {}, "2027-01-04", None)

    def test_form(self):
        self.book()
        form = lambda items, name="_No response_", day="_No response_": (
            f"### Site addresses or keywords\n\n{items}\n\n### Name (optional)\n\n{name}\n\n### Deadline (optional)\n\n{day}\n"
        )
        with patch.object(f, "fetch_page", side_effect=OSError):
            book, note = f.apply(form(URL, "My award", "2027-05-01"), client(), {}, TODAY)
        self.assertIn("could not be read", note)
        f.save(book)
        row = self.rows()[0]
        self.assertEqual((row["name"], row["deadline"], row["locked"]), ("My award", "2027-05-01", True))
        with patch.object(f, "fetch_page", return_value="Apply by March 31, 2027"):
            book, note = f.apply(form("laser\n" + URL), client("https://example.org/b", page(name="B")), {}, TODAY)
        self.assertIn("Already on the list", note)
        self.assertEqual((book["keywords"], len(book["programs"])), (["laser"], 2))
        for bad in ("", "http://", "\n".join(f"k{i}" for i in range(11))):
            with self.assertRaises(f.TopicError):
                f.apply(form(bad), client(), {}, TODAY)

    def test_remove_and_edit(self):
        self.book(dict(url=URL, name="A"))
        send = lambda **k: f.apply("```json\n" + json.dumps(k) + "\n```", None, {}, TODAY)[0]
        pid = self.rows()[0]["id"]
        f.save(send(action="set_deadline", id=pid, opens="", deadline="2027-02-01"))
        self.assertEqual(self.rows()[0]["days"], 35)
        with self.assertRaises(f.TopicError):
            send(action="set_deadline", id=pid, deadline="YYYY-MM-DD")
        f.save(send(action="remove", id=pid))
        self.assertEqual(self.rows(), [])
        self.assertEqual(f.load()["dismissed"], [pid])

    def test_untrusted_text_is_escaped(self):
        self.book(dict(url=URL, name="<script>x</script> [a](http://b)", deadline="2027-01-05", deadline_status="confirmed"))
        rows = self.rows()
        f.render_page(f.load(), rows, TODAY, "u/r")
        for out in (f.email_html(rows, TODAY, "u/r"), (f.PAGES / "fellowships.md").read_text(encoding="utf-8"), f.timeline_svg(rows, TODAY)):
            self.assertNotIn("<script>", out)
        with self.assertRaises(f.TopicError):
            f.web_url("javascript:alert(1)")

    def test_private_addresses_are_refused(self):
        with patch.object(f.socket, "getaddrinfo", return_value=[(0, 0, 0, "", ("127.0.0.1", 0))]):
            with self.assertRaises(ValueError):
                f.fetch_page("http://localhost/x")

    def test_bot_walls_are_not_read_as_pages(self):
        wall = "<p>Pardon Our Interruption. Your browser made us think you were a bot.</p>" * 5
        reply = NS(content=wall.encode(), raise_for_status=lambda: None)
        with patch.object(f.socket, "getaddrinfo", return_value=[(0, 0, 0, "", ("8.8.8.8", 0))]):
            with patch.object(f.requests, "get", return_value=reply), self.assertRaises(ValueError):
                f.fetch_page("https://example.org/x")


class Shipped(unittest.TestCase):
    def test_list_is_valid(self):
        book = f.load()
        self.assertEqual(len({p["id"] for p in book["programs"]}), len(book["programs"]))
        rows = f.current(book, f.load_state(), TODAY)
        self.assertGreater(len(f.upcoming(rows)), 10)


if __name__ == "__main__":
    unittest.main()

import json, unittest, tempfile, os, sys
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack
from email.message import EmailMessage
import topics, figures, views, fellowships, planner, paper_digest as app
import pymupdf as fitz
from PIL import Image


class Tests(unittest.TestCase):
    def test_news(self):
        feed = app.feedparser.parse(
            """<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom"><entry><id>http://arxiv.org/abs/2601.00001v2</id><title>Paper</title><arxiv:journal_ref>Journal 1, 123 (2026)</arxiv:journal_ref></entry></feed>"""
        )
        watch = {"2601.00001": {}}
        with patch.object(app, "_query_arxiv", return_value=feed):
            self.assertEqual(len(app.publications(watch, "2026-12-26")), 1)
            self.assertFalse(app.publications(watch, "2026-12-27"))

    def test_pdf(self):
        doc = fitz.open()
        pg = doc.new_page()
        pg.draw_rect((90, 80, 245, 175))
        pg.insert_text((76, 195), "FIG. 1. Sample result")
        self.assertEqual(next(figures.from_pdf(doc.tobytes()))[2], 1)

    def test_integration(self):
        with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
            root = Path(folder)
            data = root / "data"
            for module, paths in [
                (
                    topics,
                    dict(
                        TOPICS_PATH=root / "topics.yaml",
                        CONFIG_PATH=root / "config.yaml",
                        SITE_DATA_DIR=data,
                    ),
                ),
                (
                    app,
                    dict(
                        STATE=root / "tracking.json",
                        SEEN_PATH=root / "seen.json",
                        INDEX_PATH=data / "index.json",
                        DIGESTS_DIR=data / "digests",
                    ),
                ),
                (figures, dict(MEDIA=data / "media")),
                (
                    fellowships,
                    dict(
                        PATH=root / "fellowships.yaml",
                        STATE=root / "fellowship_state.json",
                        PAGES=data / "private-links",
                        fetch_page=lambda url: "Deadline: see the call",
                    ),
                ),
            ]:
                stack.enter_context(patch.multiple(module, **paths))
            fellowships.PATH.write_text(
                "programs: [{name: Grant X, url: 'https://example.org/x', deadline: '2020-03-31'}]"
            )
            topics.CONFIG_PATH.write_text("email: {to: [test@example.org]}")
            t = topics.validate_topic(
                dict(
                    name="Test",
                    keywords=["ARPES", "paused"],
                    categories=["cond-mat.str-el"],
                    settings={"paused": {"paused": True}},
                )
            )
            topics.save_topics([t])
            self.assertNotIn("paused", app.build_query(dict(t, keywords=["ARPES"])))
            rows = [
                dict(
                    id=f"2601.{i:05d}",
                    title="Test paper",
                    authors=["A"],
                    abstract="A",
                    url="https://arxiv.org",
                    pdf="https://arxiv.org",
                    categories=["cond-mat"],
                    published="2026-12-23",
                )
                for i in range(12)
            ]

            def mock(client, topic, profile, rows, cfg, summary=False):
                self.assertEqual(topic["keywords"], ["ARPES"])
                return {
                    p["id"]: dict(
                        matches=["ARPES"],
                        score=9,
                        novelty=i,
                        impact=75,
                        summary_en="English",
                        summary_ko="번역",
                        suggestions=["trARPES"],
                    )
                    for i, p in enumerate(rows)
                }

            stack.enter_context(
                patch.multiple(app, fetch_arxiv=lambda *a, **k: rows, generate=mock)
            )
            stack.enter_context(
                patch.object(app.anthropic, "Anthropic", return_value=None)
            )
            stack.enter_context(
                patch.object(
                    figures,
                    "extract",
                    return_value=[(Image.new("RGB", (240, 100)), "Fig. 1", 1)],
                )
            )
            stack.enter_context(patch.object(sys, "argv", ["paper_digest.py"]))
            stack.enter_context(
                patch.dict(
                    os.environ,
                    {
                        "GITHUB_REPOSITORY": "user/paper-digest",
                        "SMTP_USER": "x",
                        "SMTP_PASSWORD": "y",
                        "HOMEPAGE_ENABLED": "true",
                        "GITHUB_REPOSITORY_OWNER": "user",
                    },
                )
            )
            smtp = stack.enter_context(patch.object(app.smtplib, "SMTP_SSL"))
            todo = {**planner.blank(), "address": "x+todo@example.org"}
            planner.add_task(todo, "2026-12-20", "PRIVATE-TASK")
            stack.enter_context(patch.object(planner, "daily", return_value=todo))
            app.main()
            msg = smtp.return_value.__enter__.return_value.send_message.call_args.args[
                0
            ]
            html = msg.get_body(("html",)).get_content()
            self.assertNotIn("번역", html)
            self.assertIn("private-links/keywords.md", html)
            self.assertIn("Grant X", html)
            self.assertIn("PRIVATE-TASK", html)
            self.assertIn("[Daily digest]", msg["Subject"])
            self.assertEqual(msg["Reply-To"], "x+todo@example.org")
            for file in root.rglob("*"):  # everything saved here ends up in a public repository
                if file.is_file():
                    self.assertNotIn(b"PRIVATE-TASK", file.read_bytes())
            self.assertIn("issues/new?template=fellowship.yml", html)
            self.assertIn("Grant X", (data / "private-links/fellowships.md").read_text("utf-8"))
            self.assertIn(
                "private-links/"
                + views.ko_path(
                    next((data / "digests").glob("*.json")).stem, rows[0]["id"]
                ),
                html,
            )
            self.assertEqual(len(list((data / "private-links").glob("*/[0-9]*.md"))), 3)
            self.assertEqual(views.bar(0.8).count("bgcolor"), 8)
            self.assertIn("#fa6b62", views.bar(0.8))
            for change, paused in [("Pause", True), ("Resume", False)]:
                edited, _ = topics.apply_request(
                    json.dumps(
                        dict(
                            action="change_keyword",
                            keyword="ARPES",
                            topic="Test",
                            change=change,
                        )
                    ),
                    {},
                )
                self.assertEqual(edited[0]["settings"]["ARPES"]["paused"], paused)
            self.assertEqual(
                sum(m.get_content_maintype() == "image" for m in msg.walk()), 6
            )
            topics.build_site(root / "out", None, {})
            self.assertFalse((root / "out/data/private-links").exists())
            d = json.loads(next((data / "digests").glob("*.json")).read_text())
            self.assertEqual(d["n_papers"], 3)
            self.assertNotIn("fellowships", d)
            export = json.loads(next((data / "public-days").glob("*.json")).read_text())
            self.assertEqual(len(export["papers"]), 3)
            for paper in export["papers"]:
                self.assertEqual(
                    set(paper),
                    {"id", "title", "authors", "categories", "url", "pdf", "summary"},
                )
                self.assertEqual(paper["summary"], "English")
            self.assertEqual(views.rank(d)[0]["n"], 12)
            cfg = json.loads((root / "out/data/topics.json").read_text())
            cfg["topics"][0]["settings"]["ARPES"]["count"] = 2
            updated, _ = topics.apply_request(
                json.dumps(dict(cfg, action="replace")), {}
            )
            self.assertEqual(updated[0]["settings"]["ARPES"]["count"], 2)
            self.assertTrue(updated[0]["settings"]["paused"]["paused"])
            self.assertIn(
                "Translate to Korean",
                next((root / "out/data/digests").glob("*.view.json")).read_text(),
            )

    def test_small_sample(self):
        p = dict(id="x", matches=["k"], novelty=80, impact=50, focus="k")
        app.compare({}, "k", [p], [p], "2026-12-24")
        self.assertIsNone(p["top"])


if __name__ == "__main__":
    unittest.main()

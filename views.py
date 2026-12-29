from html import escape as e
from urllib.parse import urlencode, quote
from collections import Counter
import re


def rank(d):
    rows = [p for t in d["topics"] for p in t["papers"]]
    return sorted(
        rows,
        key=lambda p: -(
            6 * p["score"] + 0.25 * p.get("impact", 0) + 0.15 * p.get("novelty", 0)
        ),
    )


def plain(text):
    return re.sub(
        r"_\{?(\d+)\}?",
        lambda m: m[1].translate(str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")),
        text.replace("$", ""),
    )


def href(url, label):
    return (
        f'<a style="color:#245dde;text-decoration:none" href="{e(url)}">{e(label)}</a>'
    )


RAMP = [
    "#211442",
    "#421676",
    "#681585",
    "#972093",
    "#bf3292",
    "#db4088",
    "#ef5178",
    "#fa6b62",
    "#ff8758",
    "#ffad54",
]


def bar(value, track=False):
    n = max(0, min(10, round(value * 10)))
    colors = RAMP[:n] + (["#e8eaf2"] * (10 - n) if track else [])
    size = 7 if track else 9
    cells = "".join(
        f'<td bgcolor="{c}" width="{size}" height="{size+1}" style="font-size:1px;line-height:1px;padding:0">&nbsp;</td>'
        for c in colors
    )
    return (
        f'<table role="presentation" cellspacing="2" cellpadding="0" style="display:inline-table;vertical-align:middle;border-spacing:2px"><tr>{cells}</tr></table>'
        if cells
        else ""
    )


def private_url(repo, path):
    return f"https://github.com/{repo}/blob/main/site/data/private-links/{path}"


def ko_path(date, pid):
    return date + "/" + re.sub(r"[^a-zA-Z0-9.-]", "_", pid) + ".md"


def private_pages(folder, d, repo):
    """Write repo-only links into the existing archive commit. Exclude from Pages."""
    from topics import issue_url

    root = folder / "private-links"
    (root / d["date"]).mkdir(parents=True, exist_ok=True)
    lines = [
        "# Manage keywords",
        "Select an action and confirm with **Create**. Changes take effect on the next run. This snapshot refreshes with the digest.",
        f"[Edit all keywords and targets](https://github.com/{repo}/edit/main/topics.yaml)",
    ]
    for t in d["topics"]:
        lines.append("## " + e(t["name"]))
        url = issue_url(
            repo,
            "[topics] Add keyword",
            {"action": "add_keywords", "topic": t["name"], "keywords": ["REPLACE ME"]},
        )
        lines.append(f"[Add keyword]({url}) · Replace REPLACE ME before submitting.")
        table = ["| Keyword | Target | Controls |", "|---|---|---|"]
        for k, opt in t.get("settings", {}).items():
            links = []
            for action in ("Pause", "Resume", "Set target", "Remove"):
                req = {
                    "action": "change_keyword",
                    "topic": t["name"],
                    "keyword": k,
                    "change": action,
                }
                if action == "Set target":
                    req["count"] = opt["count"]
                url = issue_url(repo, "[topics] " + action + " " + k, req)
                links.append(f"[{action}]({url})")
            table.append(
                "| "
                + e(k).replace("|", "&#124;")
                + (" (paused)" if opt["paused"] else "")
                + " | "
                + str(opt["count"])
                + " | "
                + " · ".join(links)
                + " |"
            )
        lines.append("\n".join(table))
    lines.append("For Set target, edit count to a number from 1 to 10.")
    (root / "keywords.md").write_text("\n\n".join(lines))
    index = ["# Reading list · " + d["date"], "[Manage keywords](../keywords.md)"]
    for i, p in enumerate(rank(d), 1):
        index.append(f"## {i}. " + e(plain(p["title"])))
        index.append(e(plain(p["summary_en"])))
        index.append(f'[Abstract]({p["url"]}) · [PDF]({p["pdf"]})')
        if p.get("summary_ko"):
            index.append(
                "[Translate to Korean]("
                + ko_path(d["date"], p["id"]).split("/")[-1]
                + ")"
            )
            path = root / ko_path(d["date"], p["id"])
            path.write_text(
                "# "
                + e(plain(p["title"]))
                + "\n\n"
                + e(p["summary_ko"])
                + "\n\n[Abstract]("
                + p["url"]
                + ")\n"
            )

    (root / d["date"] / "README.md").write_text("\n\n".join(index))


def build_html(d, home, repo, preview=False, web=False):
    from topics import keyword_issue_url

    rows = rank(d)
    counts = Counter((p.get("group"), p.get("focus")) for p in rows)
    date = d["date"]

    def img(file, alt, w):
        assert re.fullmatch(r"[\w.-]+", file)
        src = (
            "data/media/" + file
            if web
            else "preview-media/" + file if preview else "cid:" + file + "@digest"
        )
        return f'<img width="{w}" style="display:block;width:100%;max-width:{w}px;height:auto" src="{src}" alt="{e(alt)}">'

    out = []
    add = out.append
    if not web:
        add(
            f'<main lang="en" style="max-width:700px;margin:auto;padding:20px 12px;font:15px/1.6 Arial,sans-serif;color:#17243a"><b style="color:#2258c6">DAILY DIGEST　 /　 {date}</b><h1 style="margin:8px 0">Today</h1>'
        )
        if d.get("todo"):
            from planner import email_html as todo_html

            add(todo_html(d["todo"], date, d.get("todo_home", "")))
        if d.get("fellowships"):
            from fellowships import email_html

            add(email_html(d["fellowships"], date, repo))
        add('<h2 style="font-size:22px;margin:28px 0 6px">Reading list</h2>')
        add(
            f'{len(rows)} picks · {d["n_scanned"]} candidates · Ranked by reading priority<p>'
        )
        if repo:
            add(href(private_url(repo, "keywords.md"), "Manage keywords"))
            add(
                " · "
                + href(
                    f"https://github.com/{repo}/edit/main/topics.yaml", "Edit settings"
                )
            )
        elif home:
            add(href(home + "?panel=settings", "Manage keywords"))
        add('</p><table width="100%" style="font-size:13px">')
        for t in d["topics"]:
            add(
                f'<tr><td colspan="3" style="padding-top:10px"><b>{e(t["name"])}</b></td></tr>'
            )
            for k, o in t.get("settings", {}).items():
                n = counts[t["name"], k]
                text = "Paused" if o["paused"] else f'{n} / {o["count"]}'
                add(
                    f'<tr><td width="45%">{e(k)}</td><td width="37%">{bar(n/o["count"],True)}</td><td align="right">{text}</td></tr>'
                )
        add("</table>")
    if d.get("news"):
        add(
            '<section style="padding:16px;background:#eff8f7;margin:18px 0"><b>Publication news</b>'
        )
        for item in d["news"]:
            add(f'<p>{href(item["url"],item["title"])}<br>{e(item["journal"])}</p>')
        add("</section>")
    for t in d["topics"]:
        if t.get("error"):
            add(f'<p>Search unavailable for {e(t["name"])}.</p>')
    add(
        '<p style="font-size:13px;color:#566781">Reading order · 60% relevance, 25% potential impact, 15% novelty. AI estimates from abstracts. Orange marks this paper among same-keyword candidates from the last 30 days. Novelty ranks require 10 papers.</p>'
    )
    for i, p in enumerate(rows, 1):
        pid = p["id"]
        focus = p.get("focus") or next(
            t["name"] for t in d["topics"] if p in t["papers"]
        )
        meta = " · ".join((p["categories"][:1] + [p.get("published", "")]))
        authors = ", ".join(p["authors"][:3]) + (
            " et al." if len(p["authors"]) > 3 else ""
        )
        add(
            f"""<article id="p-{e(pid)}" style="border-top:1px solid #dae1ed;padding:28px 0;overflow-wrap:anywhere">
        <div style="font-size:14px;color:#243250;font-weight:bold;margin-bottom:5px">#{i:02}　{e(focus)}</div>
        <div style="margin:0 0 9px;font-size:14px;color:#48546a">{bar(p["score"]/10)}　{p["score"]}/10　<span style="color:#758198">{e(meta)}</span></div>
        <h2 style="font:700 21px/1.35 Arial,sans-serif;margin:0 0 6px">{href(p["url"],plain(p["title"]))}</h2>
        <div style="color:#617087;font-size:14px">{e(authors)}</div>
        <p style="font-size:16px;line-height:1.7;margin:13px 0">{e(plain(p.get("summary_en","")))}</p>"""
        )
        ko = p.get("summary_ko")
        if web and ko:
            add(
                f'<details id="ko-{e(pid)}"><summary>Translate to Korean</summary><p lang="ko">{e(ko)}</p></details>'
            )
        else:
            link = (
                private_url(repo, ko_path(date, pid))
                if repo and ko
                else (
                    home + "?date=" + date + "&translate=" + quote(pid)
                    if home and ko
                    else "https://translate.google.com/?"
                    + urlencode(
                        {
                            "sl": "en",
                            "tl": "ko",
                            "text": p.get("summary_en", ""),
                            "op": "translate",
                        }
                    )
                )
            )
            add(href(link, "Translate to Korean"))
        add("　" + href(p["url"], "Abstract") + "　" + href(p["pdf"], "PDF"))
        for f in p.get("figures", []):
            target = p["pdf"] + (f'#page={int(f["page"])}' if f["page"] else "")
            add(
                f'<div style="margin-top:20px"><a href="{e(target)}">{img(f["file"],"Open figure in PDF",690)}</a><small style="color:#52647c">{e(f["caption"])}…</small></div>'
            )
        if "figures" in p and not p["figures"]:
            add(
                '<p style="color:#64748b;font-size:13px">Figure preview unavailable · '
                + href(p["pdf"], "View in PDF")
                + "</p>"
            )
        if p.get("plot"):
            top = f'Novelty · Top {p["top"]}%' if p.get("top") else "Small sample"
            add(
                f"""<table width="100%" style="margin:18px 0;background:#f4f7fb;border-radius:10px;padding:10px;font:14px/1.7 Arial;color:#263859">
            <tr><td width="50%">{img(p["plot"],"Novelty vs. potential impact",310)}</td>
            <td style="padding-left:14px"><b style="color:#5049d5">{top}</b><br>Novelty {p["novelty"]}/100<br>Potential impact {p["impact"]}/100<br><small>n = {p["n"]} · AI estimate</small></td></tr></table>"""
            )
        if p.get("suggestions"):
            add('<div style="font-size:14px;margin:14px 0">Track next time　')
            for k in p["suggestions"]:
                if web:
                    add(
                        f'<button class="suggest" data-topic="{e(p["group"])}" data-key="{e(k)}">+ Add {e(k)}</button> '
                    )
                elif repo:
                    add(
                        href(keyword_issue_url(repo, p["group"], k), "+ Add " + k)
                        + "　"
                    )
                else:
                    add(e(k) + "　")
            add("</div>")
        add("</article>")
    if not web:
        add(
            "<small>Keyword edits require confirmation in GitHub. Figures and abstracts belong to the linked papers.</small></main>"
        )
    return "".join(out)


def build_text(d):
    lines = ["Daily digest · " + d["date"]]
    if d.get("todo"):
        from planner import text_lines as todo_lines

        lines += todo_lines(d["todo"], d["date"])
    for item in d.get("news", []):
        lines.append(
            "Publication news · "
            + item["title"]
            + " · "
            + item["journal"]
            + " "
            + item["url"]
        )
    if d.get("fellowships"):
        from fellowships import text_lines

        lines += text_lines(d["fellowships"])
    for i, p in enumerate(rank(d), 1):
        lines.append(
            f'#{i} {p.get("focus","")} · {p["score"]}/10\n{p["title"]}\n{p["summary_en"]}\n{p["url"]}'
        )
    return "\n\n".join(lines)

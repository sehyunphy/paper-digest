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


def bar(value):
    color = "#087c70" if value >= 0.8 else "#5753d7" if value >= 0.5 else "#a35b13"
    return f'<div style="height:6px;background:#e7ecf4;border-radius:5px;overflow:hidden"><div style="height:6px;background:{color};width:{min(100,round(value*100))}%"></div></div>'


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
            f'<main lang="en" style="max-width:700px;margin:auto;padding:20px 12px;font:15px/1.6 Arial,sans-serif;color:#17243a"><b style="color:#2258c6">PAPER DIGEST　 /　 {date}</b><h1 style="margin:8px 0">Today’s reading</h1>'
        )
        add(
            f'{len(rows)} picks · {d["n_scanned"]} candidates · Ranked by reading priority<p>'
        )
        if home:
            add(
                href(
                    home + "?date=" + date + "#settings",
                    "Manage keywords · Add / Pause / Remove / Set targets",
                )
            )
        add('</p><table width="100%" style="font-size:13px">')
        for t in d["topics"]:
            add(
                f'<tr><td colspan="3" style="padding-top:10px"><b>{e(t["name"])}</b></td></tr>'
            )
            for k, o in t.get("settings", {}).items():
                n = counts[t["name"], k]
                text = "Paused" if o["paused"] else f'{n} / {o["count"]}'
                add(
                    f'<tr><td width="45%">{e(k)}</td><td width="37%">{bar(n/o["count"])}</td><td align="right">{text}</td></tr>'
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
        <b style="color:#5049d5">#{i:02}　{e(focus)}　·　Relevance {p["score"]}/10</b>
        <span style="color:#64748b;font-size:13px">　{e(meta)}</span>
        <div style="margin:10px 0 14px">{bar(p["score"]/10)}</div>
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
                home + "?date=" + date + "#ko-" + quote(pid)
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
    lines = ["Paper digest · " + d["date"]]
    for item in d.get("news", []):
        lines.append(
            "Publication news · "
            + item["title"]
            + " · "
            + item["journal"]
            + " "
            + item["url"]
        )
    for i, p in enumerate(rank(d), 1):
        lines.append(
            f'#{i} {p.get("focus","")} · {p["score"]}/10\n{p["title"]}\n{p["summary_en"]}\n{p["url"]}'
        )
    return "\n\n".join(lines)

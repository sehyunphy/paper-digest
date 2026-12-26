"""Export only the English, public portion of an archived digest."""

import json
import re
from pathlib import Path
from datetime import date
from views import plain, rank


def export_day(d, folder):
    stamp = date.fromisoformat(d["date"])
    papers = []
    seen = set()
    for p in rank(d):
        pid = p["id"]
        if not re.fullmatch(r"\d{4}\.\d{4,5}", pid) or pid in seen:
            continue
        seen.add(pid)
        summary = plain(p.get("summary_en", ""))
        if re.search(r"[가-힣]", summary):
            summary = ""
        papers.append(
            {
                "id": pid,
                "title": plain(p["title"]),
                "authors": p["authors"],
                "categories": p["categories"],
                "url": "https://arxiv.org/abs/" + pid,
                "pdf": "https://arxiv.org/pdf/" + pid,
                "summary": summary,
            }
        )
    if papers:
        folder.mkdir(parents=True, exist_ok=True)
        out = folder / f"d{stamp:%Y%m%d}.json"
        out.write_text(
            json.dumps(
                {
                    "date": stamp.isoformat(),
                    "scanned": int(d["n_scanned"]),
                    "papers": papers,
                },
                ensure_ascii=False,
                indent=1,
            )
            + "\n"
        )
        return out


if __name__ == "__main__":
    data = Path(__file__).resolve().parent / "site/data"
    for path in (data / "digests").glob("????-??-??.json"):
        export_day(json.loads(path.read_text()), data / "public-days")

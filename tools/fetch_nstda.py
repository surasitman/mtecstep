"""Fetch the NSTDA Step Challenge 2026 results from the ThaiSook Looker Studio report.

Usage
  python tools/fetch_nstda.py            # render the report, write data/nstda.json
  python tools/fetch_nstda.py dump.json  # parse a saved text dump instead (for testing)

The report is the one embedded in https://www.thaisook.org/2026/11/04/nstda-step-challenge/.
Looker Studio has no public data API, so the page is rendered in headless Chromium
(Playwright) and the numbers are read from the text on screen. index.html loads
data/nstda.json and falls back to the numbers built into the page if the file is missing.
"""
import datetime as dt
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "nstda.json")
SRC = "https://www.thaisook.org/2026/11/04/nstda-step-challenge/"
EMBED = "https://lookerstudio.google.com/embed/reporting/d58af2b6-514c-478c-8f9a-dce584e4e635/page/rMnUE"

# Every visible text node with its position on the page.
DUMP_JS = """() => {
  const out = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = w.nextNode())) {
    const t = n.textContent.trim();
    if (!t) continue;
    const r = n.parentElement.getBoundingClientRect();
    if (!r.width && !r.height) continue;
    out.push([Math.round(r.top + window.scrollY), Math.round(r.left), t]);
  }
  return out;
}"""

# Card fields in the per-colour section are tagged with invisible characters U+2060..U+2064.
CARD_TAGS = {"⁠": "n", "⁡": "joined", "⁢": "pct", "⁣": "steps", "⁤": "avg"}
TEAM_RE = re.compile(r"^สี\S+\s*\(.+\)$")
NUM_RE = re.compile(r"^[\d,]+(\.\d+)?$")


def num(s):
    return float(s.replace(",", ""))


def render():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1280, "height": 5000}, locale="th-TH")
        pg.goto(EMBED, wait_until="networkidle", timeout=120_000)
        # wait until the ranking scores have rendered
        pg.wait_for_function(
            "() => [...document.querySelectorAll('*')].some(e => /^\\d{2,3}\\.\\d{2}$/.test(e.textContent.trim()))",
            timeout=120_000,
        )
        pg.wait_for_timeout(5000)
        items = pg.evaluate(DUMP_JS)
        b.close()
    return items


def parse(items):
    items = [(int(y), int(x), t) for y, x, t in items]
    # top tiles: the two largest plain integers near the top are total steps and participants
    texts = [t for _, _, t in items]
    updated = next((m.group(0) for t in texts if (m := re.fullmatch(r"\d{2}/\d{2}/\d{4} \d{2}:\d{2}", t))), None)

    # ranking rows: a team name with numbers on the same line (pts, N, score)
    teams = []
    for y, x, t in items:
        if not TEAM_RE.match(t) or t.startswith(tuple(CARD_TAGS)):
            continue
        row = sorted((xx, tt) for yy, xx, tt in items if abs(yy - y) <= 30 and xx > x and NUM_RE.match(tt))
        if len(row) < 3:
            continue
        vals = [num(tt) for _, tt in row]
        score = next(v for v in vals if v != int(v)) if any(v != int(v) for v in vals) else vals[-1]
        ints = [int(v) for v in vals if v == int(v)]
        if len(ints) < 2 or any(tm["name"] == t for tm in teams):
            continue
        teams.append({"name": t, "pts": ints[0], "n": ints[1], "score": score, "y": y})
    if len(teams) < 5:
        raise SystemExit(f"found only {len(teams)} teams in the report; the layout may have changed")
    teams.sort(key=lambda d: d["y"])

    # per-colour cards: tagged values, grouped into cards by their N value
    cards = {}
    for y, x, t in items:
        tag = CARD_TAGS.get(t[:1])
        if not tag:
            continue
        cards.setdefault((x // 300, None), []).append((y, tag, num(t[1:])))
    found = []
    for col in cards.values():
        col.sort()
        cur = None
        for y, tag, v in col:
            if tag == "n":
                cur = {"n": int(v)}
                found.append(cur)
            elif cur is not None:
                cur[tag] = v
    for tm in teams:
        c = next((c for c in found if c["n"] == tm["n"] and "joined" in c), None)
        if c:
            tm["joined"] = int(c["joined"])
            tm["steps"] = int(c.get("steps", 0))

    # top tiles: total steps is the largest number on the page; participants is the tile next to it
    big = [(y, x, num(t)) for y, x, t in items if NUM_RE.match(t) and "." not in t]
    total_steps = int(max(v for _, _, v in big))
    ty = next(y for y, x, v in big if v == total_steps)
    below = sorted((y, x, v) for y, x, v in big if ty < y < ty + 400)
    participants = int(below[0][2]) if below else None

    return {
        "source": SRC,
        "embed": EMBED,
        "updated": dt.datetime.strptime(updated, "%d/%m/%Y %H:%M").strftime("%Y-%m-%dT%H:%M") if updated else None,
        "fetched": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "totalSteps": total_steps,
        "participants": participants,
        "teams": [{k: tm[k] for k in ("name", "pts", "n", "joined", "steps") if k in tm} for tm in teams],
    }


def main(args):
    items = json.load(open(args[0], encoding="utf-8")) if args else render()
    data = parse(items)
    for tm in data["teams"]:
        print(f'{tm["name"]}: {tm["pts"]} / sqrt({tm["n"]}) joined={tm.get("joined")} steps={tm.get("steps")}')
    print("updated", data["updated"], "total", data["totalSteps"], "participants", data["participants"])
    old = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    if {k: v for k, v in old.items() if k != "fetched"} == {k: v for k, v in data.items() if k != "fetched"}:
        print("no change")
        return
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("wrote data/nstda.json")


if __name__ == "__main__":
    main(sys.argv[1:])

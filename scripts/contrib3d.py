#!/usr/bin/env python3
"""Draw every year of public GitHub contributions as one isometric SVG.

Reads the contribution calendar for each login from the GitHub GraphQL API
and writes assets/contributions-light.svg and assets/contributions-dark.svg.
Standard library only. Needs a token in GH_TOKEN or GITHUB_TOKEN.
"""
import datetime
import json
import math
import os
import sys
import urllib.request

LOGINS = os.environ.get("CONTRIB_LOGINS", "brettleehari,pitchdarkdata").split(",")
START_YEAR = int(os.environ.get("CONTRIB_START_YEAR", "2017"))
OUT_DIR = os.environ.get("CONTRIB_OUT_DIR", "assets")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")

A, B = 6.0, 3.0          # half-width and half-height of one cell on screen
INSET = 0.86             # cell size relative to its grid slot
YEAR_GAP = 2             # empty rows between two years
UNIT = 6.5               # bar height in px per sqrt(contribution)

THEMES = {
    "light": {
        "text": "#57606a",
        "strong": "#24292f",
        "empty": "#ebedf0",
        # top, left, right face per level, primary account
        "a": [("#9be9a8", "#7fd08d", "#6cbb7a"), ("#40c463", "#34a853", "#2b9247"),
              ("#30a14e", "#27873f", "#1f7034"), ("#216e39", "#1a5a2e", "#144824")],
        # second account
        "b": [("#a5d6ff", "#86bfee", "#70a9da"), ("#54aeff", "#4294e0", "#357dc2"),
              ("#218bff", "#1a74d8", "#145fb4"), ("#0969da", "#0757b5", "#054692")],
    },
    "dark": {
        "text": "#8b949e",
        "strong": "#e6edf3",
        "empty": "#161b22",
        "a": [("#0e4429", "#0b3721", "#092c1a"), ("#006d32", "#005a29", "#004920"),
              ("#26a641", "#1f8a36", "#19712c"), ("#39d353", "#2fb045", "#268f38")],
        "b": [("#0c2d6b", "#0a2558", "#081d46"), ("#1158c7", "#0e49a6", "#0b3b87"),
              ("#388bfd", "#2e74d4", "#255fae"), ("#79c0ff", "#64a2d9", "#5086b5")],
    },
}


def fetch(login, year):
    query = """query($login:String!,$from:DateTime!,$to:DateTime!){
      user(login:$login){contributionsCollection(from:$from,to:$to){
        contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
    body = json.dumps({"query": query, "variables": {
        "login": login,
        "from": f"{year}-01-01T00:00:00Z",
        "to": f"{year}-12-31T23:59:59Z"}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"bearer {TOKEN}", "User-Agent": "contrib3d"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if data.get("errors"):
        raise SystemExit(f"GraphQL error for {login} {year}: {data['errors']}")
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}


def level(count):
    return 0 if count <= 1 else 1 if count <= 3 else 2 if count <= 7 else 3


def pts(points):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


def build(years, counts, theme):
    """counts[login][iso_date] -> int. Returns the SVG text."""
    t = THEMES[theme]
    n = len(years)
    band = 7 + YEAR_GAP
    cells = []     # (depth, svg fragment) for raised bars
    out = []
    labels = []
    for i, year in enumerate(years):
        base_row = (n - 1 - i) * band          # first year sits at the front
        jan1 = datetime.date(year, 1, 1)
        offset = (jan1.weekday() + 1) % 7      # Sunday-based column offset
        empty = []
        day = jan1
        total = 0
        while day.year == year:
            idx = (day - jan1).days + offset
            week, wd = divmod(idx, 7)
            row = base_row + wd
            cx, cy = (week - row) * A, (week + row) * B
            a, b = A * INSET, B * INSET
            iso = day.isoformat()
            stack = [(k, counts[login].get(iso, 0)) for k, login in zip("ab", LOGINS)]
            total += sum(c for _, c in stack)
            if not any(c for _, c in stack):
                empty.append(f"M{cx:.1f},{cy - b:.1f}l{a:.1f},{b:.1f}l{-a:.1f},{b:.1f}l{-a:.1f},{-b:.1f}z")
            else:
                z = 0.0
                frag = []
                for key, c in stack:
                    if not c:
                        continue
                    h = UNIT * math.sqrt(c)
                    top, left, right = t[key][level(c)]
                    lo, hi = cy - z, cy - z - h
                    frag.append(f'<polygon fill="{left}" points="{pts([(cx - a, lo), (cx, lo + b), (cx, hi + b), (cx - a, hi)])}"/>')
                    frag.append(f'<polygon fill="{right}" points="{pts([(cx, lo + b), (cx + a, lo), (cx + a, hi), (cx, hi + b)])}"/>')
                    frag.append(f'<polygon fill="{top}" points="{pts([(cx, hi - b), (cx + a, hi), (cx, hi + b), (cx - a, hi)])}"/>')
                    z += h
                cells.append((week + row, week, "".join(frag)))
            day += datetime.timedelta(days=1)
        out.append(f'<path fill="{t["empty"]}" d="{"".join(empty)}"/>')
        # label at the December end of the band
        lw, lr = 54.2, base_row + 3
        lx, ly = (lw - lr) * A, (lw + lr) * B
        labels.append(
            f'<text x="{lx:.1f}" y="{ly + 4:.1f}"><tspan fill="{t["strong"]}" font-weight="600">{year}</tspan>'
            f'<tspan dx="8">{total:,}</tspan></text>')
    out.extend(frag for _, _, frag in sorted(cells, key=lambda c: (c[0], c[1])))

    rows = n * band - YEAR_GAP
    max_h = UNIT * math.sqrt(max(
        (sum(counts[l].get(d, 0) for l in LOGINS) for l0 in LOGINS for d in counts[l0]), default=1) or 1)
    min_x, max_x = -rows * A - 8, 54.2 * A + 96
    min_y, max_y = -max_h - 34, (53 + rows) * B + 12
    width, height = max_x - min_x, max_y - min_y

    legend_y = min_y + 16
    legend = [f'<text x="{min_x + 8:.1f}" y="{legend_y:.1f}" fill="{t["strong"]}" font-weight="600">'
              f'Public contributions, {years[0]} to {years[-1]}</text>']
    lx = min_x + 8
    for key, login in zip("ab", LOGINS):
        legend.append(f'<rect x="{lx:.1f}" y="{legend_y + 10:.1f}" width="10" height="10" rx="2" fill="{t[key][2][0]}"/>')
        legend.append(f'<text x="{lx + 15:.1f}" y="{legend_y + 19:.1f}">@{login}</text>')
        lx += 15 + 7 * (len(login) + 1) + 14

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{min_x:.0f} {min_y:.0f} {width:.0f} {height:.0f}" '
        f'width="{width:.0f}" height="{height:.0f}" role="img" '
        f'aria-label="Public GitHub contributions per day, {years[0]} to {years[-1]}">'
        f'<g font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" '
        f'font-size="12" fill="{t["text"]}">'
        + "".join(out) + "".join(labels) + "".join(legend) + "</g></svg>\n")


def main():
    if not TOKEN:
        sys.exit("Set GH_TOKEN or GITHUB_TOKEN")
    years = list(range(START_YEAR, datetime.date.today().year + 1))
    counts = {login: {} for login in LOGINS}
    for login in LOGINS:
        for year in years:
            counts[login].update(fetch(login, year))
    os.makedirs(OUT_DIR, exist_ok=True)
    for theme in THEMES:
        with open(os.path.join(OUT_DIR, f"contributions-{theme}.svg"), "w") as fh:
            fh.write(build(years, counts, theme))
    for login in LOGINS:
        print(login, sum(counts[login].values()))


if __name__ == "__main__":
    main()

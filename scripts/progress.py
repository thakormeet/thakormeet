"""Record daily GitHub / LeetCode / Codeforces progress, draw progress/growth.svg,
and write the latest solved problems into README.md.

Runs in GitHub Actions once a day. Standard library only.
"""
import csv, datetime as dt, json, os, sys, urllib.request
from xml.sax.saxutils import escape

GH_USER = "thakormeet"
LC_USER = "meetdgaf"
CF_USER = "thakormeet2803"
START = "2026-12-18"  # the day Meet locked in
DATA = "progress/data.csv"
SVG = "progress/growth.svg"
FIELDS = ["date", "github", "leetcode", "codeforces"]


def http(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "profile-progress", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def github_since_start(today):
    """Contributions from START up to today (counted from the contribution calendar)."""
    token = os.environ["GITHUB_TOKEN"]
    q = """query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){contributionsCollection(from:$f,to:$t){
      contributionCalendar{totalContributions}}}}"""
    body = json.dumps({"query": q, "variables": {"u": GH_USER, "f": START + "T00:00:00Z", "t": today + "T23:59:59Z"}}).encode()
    r = http("https://api.github.com/graphql", body, {"Authorization": "bearer " + token, "Content-Type": "application/json"})
    return r["data"]["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]


def leetcode_solved():
    q = "query($u:String!){matchedUser(username:$u){submitStatsGlobal{acSubmissionNum{difficulty count}}}}"
    body = json.dumps({"query": q, "variables": {"u": LC_USER}}).encode()
    r = http("https://leetcode.com/graphql", body, {"Content-Type": "application/json", "Referer": "https://leetcode.com/"})
    for row in r["data"]["matchedUser"]["submitStatsGlobal"]["acSubmissionNum"]:
        if row["difficulty"] == "All":
            return row["count"]
    raise ValueError("no All row")


def codeforces_solved():
    r = http(f"https://codeforces.com/api/user.status?handle={CF_USER}")
    return len({(s["problem"].get("contestId"), s["problem"]["index"]) for s in r["result"] if s.get("verdict") == "OK"})


def latest_leetcode():
    q = "query($u:String!){recentAcSubmissionList(username:$u,limit:1){title titleSlug timestamp}}"
    body = json.dumps({"query": q, "variables": {"u": LC_USER}}).encode()
    r = http("https://leetcode.com/graphql", body, {"Content-Type": "application/json", "Referer": "https://leetcode.com/"})
    s = r["data"]["recentAcSubmissionList"][0]
    return s["title"], f"https://leetcode.com/problems/{s['titleSlug']}/", int(s["timestamp"])


def latest_codeforces():
    r = http(f"https://codeforces.com/api/user.status?handle={CF_USER}&from=1&count=50")
    s = next(x for x in r["result"] if x.get("verdict") == "OK")
    p = s["problem"]
    cid = p.get("contestId")
    url = f"https://codeforces.com/problemset/problem/{cid}/{p['index']}" if cid else f"https://codeforces.com/profile/{CF_USER}"
    title = f"{p['index']}. {p['name']}" + (f" ({p['rating']})" if p.get("rating") else "")
    return title, url, s["creationTimeSeconds"]


IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
MARK_BEGIN, MARK_END = "<!-- BEGIN LATEST SOLVE -->", "<!-- END LATEST SOLVE -->"


def update_latest_solve():
    parts = []
    for site, fn in (("LeetCode", latest_leetcode), ("Codeforces", latest_codeforces)):
        try:
            title, url, ts = fn()
            when = dt.datetime.fromtimestamp(ts, IST).strftime("%d %b")
            parts.append(f"<b>{site}</b>: <a href=\"{url}\">{escape(title)}</a> <sub>({when})</sub>")
        except Exception as e:
            print(f"latest {site} failed: {e}", file=sys.stderr)
    if not parts:
        return
    line = "<p align=\"center\">🧩 <b>Latest solve</b> → " + " &nbsp;·&nbsp; ".join(parts) + "</p>"
    with open("README.md", encoding="utf-8") as f:
        readme = f.read()
    if MARK_BEGIN not in readme:
        return
    a = readme.index(MARK_BEGIN) + len(MARK_BEGIN)
    b = readme.index(MARK_END)
    with open("README.md", "w", encoding="utf-8") as f:
        f.write(readme[:a] + "\n" + line + "\n" + readme[b:])


def load():
    if not os.path.exists(DATA):
        return []
    with open(DATA) as f:
        return [{k: (v if k == "date" else int(v)) for k, v in row.items()} for row in csv.DictReader(f)]


def save(rows):
    os.makedirs("progress", exist_ok=True)
    with open(DATA, "w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)


def nice_max(v):
    """Smallest of 4 equal grid steps (1, 2, 5, 10, ...) that fits v."""
    step = 1
    while True:
        for m in (1, 2, 5):
            if step * m * 4 >= v:
                return step * m * 4
        step *= 10


def fmt(d):
    return dt.date.fromisoformat(d).strftime("%d %b %Y")


def draw(rows):
    W, H, L, R, T, B = 820, 360, 60, 30, 92, 50
    pw, ph = W - L - R, H - T - B
    series = [("github", "GitHub contributions", "#58a6ff"), ("leetcode", "LeetCode solved", "#ffa116"), ("codeforces", "Codeforces solved", "#e05d5d")]
    top = nice_max(max([1] + [r[k] for r in rows for k, _, _ in series]))
    n = len(rows)
    x = lambda i: L + (pw / 2 if n == 1 else pw * i / (n - 1))
    y = lambda v: T + ph - ph * v / top
    days = (dt.date.fromisoformat(rows[-1]["date"]) - dt.date.fromisoformat(START)).days + 1
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Segoe UI,Helvetica,Arial,sans-serif">',
         f'<rect width="{W}" height="{H}" rx="12" fill="#1a1b27"/>',
         f'<text x="{L}" y="34" fill="#c0caf5" font-size="20" font-weight="700">🚀 The Climb</text>',
         f'<text x="{L}" y="56" fill="#9aa5ce" font-size="13">Started from 0 on {fmt(START)} · day {days} · updates itself</text>']
    lx = L
    for k, label, c in series:
        txt = f"{label}: {rows[-1][k]}"
        o.append(f'<rect x="{lx}" y="68" width="12" height="12" rx="3" fill="{c}"/><text x="{lx + 18}" y="79" fill="#c0caf5" font-size="13">{escape(txt)}</text>')
        lx += 40 + len(txt) * 7.4
    for i in range(5):
        v = top * i / 4
        yy = y(v)
        o.append(f'<line x1="{L}" y1="{yy:.1f}" x2="{W - R}" y2="{yy:.1f}" stroke="#2a2e45"/>')
        o.append(f'<text x="{L - 10}" y="{yy + 4:.1f}" fill="#737aa2" font-size="11" text-anchor="end">{int(v)}</text>')
    ticks = sorted({0, n - 1} | ({(n - 1) // 2} if n > 4 else set()))
    for i in ticks:
        anchor = "middle" if n == 1 else ("start" if i == 0 else "end" if i == n - 1 else "middle")
        o.append(f'<text x="{x(i):.1f}" y="{H - 22}" fill="#737aa2" font-size="11" text-anchor="{anchor}">{fmt(rows[i]["date"])}</text>')
    for k, _, c in series:
        pts = " ".join(f"{x(i):.1f},{y(r[k]):.1f}" for i, r in enumerate(rows))
        if n > 1:
            o.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>')
        o.append(f'<circle cx="{x(n - 1):.1f}" cy="{y(rows[-1][k]):.1f}" r="5" fill="{c}" stroke="#1a1b27" stroke-width="2"/>')
    if n == 1:
        o.append(f'<text x="{L + 12}" y="{T + 24}" fill="#9aa5ce" font-size="14">Day 1. The line starts here and goes up from tomorrow 🚀</text>')
    o.append("</svg>")
    with open(SVG, "w", encoding="utf-8") as f:
        f.write("\n".join(o))


def main():
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date().isoformat()
    rows = load()
    last = rows[-1] if rows else {"github": 0, "leetcode": 0, "codeforces": 0}
    row = {"date": today}
    for key, fn in (("github", lambda: github_since_start(today)), ("leetcode", leetcode_solved), ("codeforces", codeforces_solved)):
        try:
            row[key] = fn()
        except Exception as e:  # keep yesterday's number if a site is down
            print(f"{key} fetch failed: {e}", file=sys.stderr)
            row[key] = last[key]
    rows = [r for r in rows if r["date"] != today] + [row]
    save(rows)
    draw(rows)
    update_latest_solve()
    print(row)


if __name__ == "__main__":
    main()

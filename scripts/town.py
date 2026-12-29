"""Draws one town per year (assets/town-2026.svg ...) and lists the years in README.md.

Each plot of land is one day, with taller buildings on busier days.

Runs daily in GitHub Actions (.github/workflows/town.yml). Standard library only.
  GITHUB_TOKEN=... python scripts/town.py            real contribution data
  python scripts/town.py --counts days.json          {"2026-01-31": 3, ...} for a local preview
"""
import calendar, datetime as dt, glob, json, math, os, re, sys, urllib.request, zlib

USER = os.environ.get("TOWN_USER", "tiqdy")
W, H = 850, 610
HW, HH = 13.2, 6.6            # half width and half height of one plot
GAP = 1.9                     # road width, in plots
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono',monospace"


def ask(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": variables}).encode(),
        {"Authorization": "bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": USER},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors") or not (body.get("data") or {}).get("user"):
        sys.exit("GitHub did not return the data: " + json.dumps(body.get("errors")))
    return body["data"]["user"]["contributionsCollection"]


def fetch():
    """Every day with contributions since the account's first active year."""
    days = {}
    for year in ask("query($u:String!){user(login:$u){contributionsCollection{contributionYears}}}", u=USER)["contributionYears"]:
        got = ask(
            "query($u:String!,$a:DateTime!,$b:DateTime!){user(login:$u){contributionsCollection(from:$a,to:$b)"
            "{contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}",
            u=USER, a=f"{year}-01-01T00:00:00Z", b=f"{year}-12-31T23:59:59Z")
        for week in got["contributionCalendar"]["weeks"]:
            for d in week["contributionDays"]:
                if d["contributionCount"]:
                    days[d["date"]] = d["contributionCount"]
    return days


def longest_streak(days):
    best = run = 0
    prev = None
    for d in sorted(dt.date.fromisoformat(k) for k, v in days.items() if v):
        run = run + 1 if prev and (d - prev).days == 1 else 1
        best, prev = max(best, run), d
    return best


def iso(x, y, z=0.0):
    return OX + (x - y) * HW, OY + (x + y) * HH - z


def poly(points, fill, extra=""):
    return '<path d="M' + "L".join(f"{x:.1f} {y:.1f}" for x, y in points) + f'Z" fill="{fill}"{extra}/>'


def flat(x, y, w, d, fill, z=0.0):
    return poly([iso(x, y, z), iso(x + w, y, z), iso(x + w, y + d, z), iso(x, y + d, z)], fill)


def box(x, y, w, d, z, h, top, left, right):
    return (poly([iso(x, y + d, z), iso(x + w, y + d, z), iso(x + w, y + d, z + h), iso(x, y + d, z + h)], left)
            + poly([iso(x + w, y, z), iso(x + w, y + d, z), iso(x + w, y + d, z + h), iso(x + w, y, z + h)], right)
            + flat(x, y, w, d, top, z + h))


def windows(x, y, w, d, h, seed):
    s = ""
    for row in range(max(0, int((h - 3) // 7))):
        z = 4 + row * 7
        for i in range(2):
            on = (seed * 7 + row * 5 + i * 3) % 5
            a = x + w * (0.18 + 0.42 * i)
            s += poly([iso(a, y + d, z), iso(a + w * .22, y + d, z), iso(a + w * .22, y + d, z + 3.6), iso(a, y + d, z + 3.6)],
                      "#ffd97a" if on else "#16315c", f' class="t{on}"' if on in (1, 2) else "")
            b = y + d * (0.18 + 0.42 * i)
            s += poly([iso(x + w, b, z), iso(x + w, b + d * .22, z), iso(x + w, b + d * .22, z + 3.6), iso(x + w, b, z + 3.6)],
                      "#ffc24d" if (on + i) % 3 else "#10264a")
    return s


def tree(x, y, seed):
    cx, cy = iso(x + .5, y + .5)
    r = 3.6 + seed % 3 * .7
    return (f'<path d="M{cx:.1f} {cy:.1f}v-6" stroke="#6b4a33" stroke-width="1.8"/>'
            f'<circle cx="{cx:.1f}" cy="{cy - 8:.1f}" r="{r:.1f}" fill="#3fa877"/><circle cx="{cx - 1:.1f}" cy="{cy - 9:.1f}" r="{r * .55:.1f}" fill="#62c795"/>')


def house(x, y, seed):
    m, w, h, r = .16, .68, 7, 6
    a, b, c, d = x + m, y + m, x + m + w, y + m + w
    roof = ["#ff5d6c", "#ffc24d", "#e58a4a"][seed % 3]
    dark = ["#c93f50", "#d99a2b", "#b8662f"][seed % 3]
    mid = b + w / 2
    return (box(a, b, w, w, 0, h, "#f7f4ec", "#f7f4ec", "#d5d0c2")
            + poly([iso(c, b, h), iso(c, d, h), iso(c, mid, h + r)], "#d5d0c2")
            + poly([iso(a, b, h), iso(c, b, h), iso(c, mid, h + r), iso(a, mid, h + r)], dark)
            + poly([iso(a, d, h), iso(c, d, h), iso(c, mid, h + r), iso(a, mid, h + r)], roof)
            + poly([iso(a + .26, d, 0), iso(a + .44, d, 0), iso(a + .44, d, 4.5), iso(a + .26, d, 4.5)], "#7a4a2c"))


BLOCKS = {2: ("#8fe0b8", "#5fd49a", "#3aa673"), 3: ("#9bd0ff", "#4da3ff", "#2d74c4"), 4: ("#d8b8ff", "#a978ec", "#7a4dbd")}


def building(x, y, n, level, top, seed):
    if level == 1:
        return house(x, y, seed)
    h = {2: 17, 3: 32, 4: 48}[level] + (22 * math.sqrt(n / top) if level == 4 else seed % 3 * 3)
    m = .1
    s = box(x + m, y + m, 1 - 2 * m, 1 - 2 * m, 0, h, *BLOCKS[level]) + windows(x + m, y + m, 1 - 2 * m, 1 - 2 * m, h, seed)
    if level == 4:
        cx, cy = iso(x + .5, y + .5, h)
        s += box(x + .3, y + .3, .4, .4, h, 6, "#efe0ff", "#c9a4f7", "#9466d6")
        s += f'<path d="M{cx:.1f} {cy - 6:.1f}v-11" stroke="#efe0ff" stroke-width="1.4"/><circle class="t1" cx="{cx:.1f}" cy="{cy - 18:.1f}" r="2" fill="#ff5d6c"/>'
    return s


def text(x, y, t, size, fill, weight=400, anchor="start"):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{t}</text>'


def draw(days, today, unit, which):
    months = [(which, m) for m in range(1, 13)]
    year = {d: c for d, c in days.items() if d[:4] == str(which) and dt.date.fromisoformat(d) <= today and c}
    top = max(year.values(), default=1)
    ranked = sorted(year.values())
    cut = [ranked[min(len(ranked) - 1, int(len(ranked) * q))] for q in (.4, .7, .9)] if ranked else [1, 2, 3]

    def level(n):
        return 4 if n == top and top > 2 else 1 + sum(n > c for c in cut)   # the busiest day is always a tower

    cols, rows = 4 * 7 + 5 * GAP, 3 * 6 + 4 * GAP
    global OX, OY
    OX, OY = W / 2 - (cols - rows) * HW / 2, 152
    ground = box(0, 0, cols, rows, -14, 14, "#2a3550", "#1a2238", "#141b2e")
    cars, scene = [], []
    for by in range(4):                                   # dashed lines along the long roads
        y = by * (6 + GAP) + GAP / 2
        for i in range(int(cols / 1.6)):
            x = i * 1.6 + .4
            if by == 0 or (x - GAP) % (7 + GAP) > (5.6 if by == 1 and x < 9 else 3):   # leave room for month names
                ground += flat(x, y - .04, .7, .08, "#7f8db3")
    for i, (yy, mm) in enumerate(months):
        gx, gy = GAP + i % 4 * (7 + GAP), GAP + i // 4 * (6 + GAP)
        ground += box(gx - .12, gy - .12, 7.24, 6.24, 0, 2, "#3d6f62", "#2b5148", "#234239")
        x0, y0 = iso(gx + .1, gy + 6 + GAP * .5 + .72)
        ground += (f'<text transform="matrix(.894 .447 -.894 .447 {x0:.1f} {y0:.1f})" font-size="17" font-weight="700" fill="#ffffff">'
                   f'{calendar.month_abbr[mm]}{" " + str(yy) if i == 0 or mm == 1 else ""}</text>')
        start = dt.date(yy, mm, 1).weekday()
        for day in range(1, calendar.monthrange(yy, mm)[1] + 1):
            slot = start + day - 1
            px, py = gx + slot % 7, gy + slot // 7
            date = dt.date(yy, mm, day)
            seed = zlib.crc32(date.isoformat().encode()) % 101
            n = year.get(date.isoformat(), 0)
            if date > today:
                ground += flat(px + .08, py + .08, .84, .84, "#33594f", 2)
                continue
            ground += flat(px + .05, py + .05, .9, .9, "#57a184" if (slot + slot // 7) % 2 else "#4f967a", 2)
            if n:
                art = building(px, py, n, level(n), top, seed)
                scene.append((py, px, f'<g class="b" style="animation-delay:{.2 + (i * 5 + slot) * .012:.2f}s">{art}</g>'))
            elif seed % 5 == 0:
                scene.append((py, px, tree(px, py, seed)))
    for k, (by, colour, secs) in enumerate([(0, "#ff5d6c", 17), (1, "#ffc24d", 13), (2, "#4da3ff", 15), (3, "#f7f4ec", 19)]):
        y = by * (6 + GAP) + GAP / 2 + (.18 if k % 2 else -.62)
        art = box(0, y, 1.05, .44, 0, 4, colour, colour, colour) + box(.25, y + .05, .5, .34, 4, 3, "#dff0ff", "#9cc4e8", "#7aa5cc")
        a, b = (0, cols - 1.05) if k % 2 else (cols - 1.05, 0)
        css = f"@keyframes c{k}{{from{{transform:translate({a * HW:.0f}px,{a * HH:.0f}px)}}to{{transform:translate({b * HW:.0f}px,{b * HH:.0f}px)}}}}.c{k}{{animation:c{k} {secs}s linear infinite}}"
        cars.append(css)
        rest = (4 + k * 8)
        scene.append((y, -1, f'<g transform="translate(0 0)"><g class="c{k}" style="transform:translate({rest * HW:.0f}px,{rest * HH:.0f}px)">{art}</g></g>'))
    scene.sort(key=lambda s: (s[0], s[1]))

    total, count, streak = sum(days.values()), sum(year.values()), longest_streak(year)
    busiest = max(year, key=lambda d: (year[d], d), default=None)
    label = f"{count} {unit} in {which}. Longest streak: {streak} day{'' if streak == 1 else 's'}. {total} {unit} in total."
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{label}" font-family="{FONT}"><title>{label}</title>',
         "<style>@keyframes up{from{transform:translateY(16px);opacity:0}}.b{animation:up .5s ease-out both}@keyframes tw{50%{opacity:.25}}.t1{animation:tw 3.1s infinite}.t2{animation:tw 4.7s 1s infinite}" + "".join(cars)
         + "@media(prefers-reduced-motion:reduce){*{animation:none!important}}</style>",
         f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="14" fill="#0d1424" stroke="#2a3a60" stroke-width="2"/>',
         text(28, 66, f"{count:,}", 46, "#ffffff", 700), text(28, 92, f"{unit} in {which}", 16, "#9fc9ff"),
         text(W - 28, 48, f"{total:,} in total", 16, "#e4ecff", 700, "end"),
         text(W - 28, 72, f"longest streak: {streak} day{'s' if streak != 1 else ''}", 16, "#ffd27a", 400, "end")]
    if busiest:
        b = dt.date.fromisoformat(busiest)
        s.append(text(W - 28, 96, f"busiest day: {b.day} {calendar.month_abbr[b.month]} ({year[busiest]})", 16, "#8fe0b8", 400, "end"))
    s += [ground] + [x[2] for x in scene]
    s += [text(28, H - 48, "one plot = one day", 14, "#a9b9de"), text(28, H - 26, "taller = busier", 14, "#a9b9de"),
          text(W - 28, H - 26, f"updated {today.day} {calendar.month_abbr[today.month]} {today.year}", 14, "#a9b9de", 400, "end") if which == today.year else "", "</svg>"]
    with open(f"assets/town-{which}.svg", "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(s))
    print(label)
    return count, label


def build(days, today, unit):
    years = sorted({int(d[:4]) for d, c in days.items() if c} | {today.year}, reverse=True)
    os.makedirs("assets", exist_ok=True)
    for old in glob.glob("assets/town*.svg"):
        os.remove(old)
    made = {y: draw(days, today, unit, y) for y in years}
    shown = next((y for y in years if made[y][0]), years[0])      # newest year with activity starts open
    block = "Pick a year to visit its town.\n\n"
    for y in years:
        count, label = made[y]
        block += (f"<details{' open' if y == shown else ''}>\n<summary><b>{y}</b> ({count:,} {unit})</summary>\n<br/>\n<div align=\"center\">\n"
                  f'<picture><img src="./assets/town-{y}.svg" width="850" alt="3D town for {y}. {label}" /></picture>\n</div>\n</details>\n\n')
    with open("README.md", encoding="utf-8", newline="") as f:
        text_in = f.read()
    nl = "\r\n" if "\r\n" in text_in else "\n"
    out, n = re.subn(r"(<!-- town:start -->).*?(<!-- town:end -->)", lambda m: m[1] + ("\n\n" + block).replace("\n", nl) + m[2], text_in, flags=re.S)
    if n != 1:
        sys.exit("README.md needs one <!-- town:start --> and <!-- town:end --> pair")
    with open("README.md", "w", encoding="utf-8", newline="") as f:
        f.write(out)


if __name__ == "__main__":
    now = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=7)).date()   # Jakarta date
    if "--counts" in sys.argv:
        with open(sys.argv[sys.argv.index("--counts") + 1]) as f:
            build(json.load(f), now, "commits")
    else:
        build(fetch(), now, "contributions")

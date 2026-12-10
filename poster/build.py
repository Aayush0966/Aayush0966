#!/usr/bin/env python3
"""Build the profile poster's per-section SVGs (03 Poster).

The poster is split into one SVG per section so a section can be updated
without redrawing everything:

    poster/hero.svg       static: eyebrow, headline, intro, mountains, band
    poster/spotlight.svg  spotlight + Pip mascot (live: level / XP / streak)
    poster/now.svg        static: Now strip
    poster/shiplog.svg    ship log (entries in SHIP_LOG below, newest first)
    poster/streak.svg     streak + trophies (live: streak / repos / XP)
    poster/footer.svg     billing footer (live: level / streak)

A GitHub Action runs this every 6 hours and on push (see
.github/workflows/poster.yml). It fetches live numbers with the same
helpers pet.py uses, so the poster never goes stale. On any fetch failure
it exits quietly without writing -- the old SVGs stay up.

Usage:
    python3 poster/build.py                        # live fetch, write poster/
    python3 poster/build.py --mock 780 21 0 46    # test: 780 XP, 21-day
                                                   # streak, active today,
                                                   # 46 public repos
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pet  # noqa: E402  (repo-root pet.py: activity fetch + Pip art)

USERNAME = "Aayush0966"
OUT_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- palette
BG = "#15211c"
CREAM = "#F5EFE0"
MUTED = "#9AB0A0"
BODY = "#CFE0D2"
AMBER = "#F2A541"
RED = "#E8401F"
BAND = "#C1272D"
LINE = "#2C4638"
TEAL = "#3EC6B0"
SANS = "'Liberation Sans', Arial, Helvetica, sans-serif"
MONO = "'Liberation Mono', 'DejaVu Sans Mono', monospace"

STARS = """<g fill="{c}" opacity="0.6">
    <circle cx="90" cy="45" r="2.5"/><circle cx="220" cy="90" r="2"/><circle cx="350" cy="40" r="2.5"/>
    <circle cx="480" cy="70" r="2"/><circle cx="640" cy="35" r="2.5"/><circle cx="760" cy="80" r="2"/>
    <circle cx="1100" cy="50" r="2.5"/><circle cx="1150" cy="190" r="2"/><circle cx="560" cy="130" r="2"/>
  </g>""".format(c=CREAM)

BIRDS = """<g stroke="{c}" stroke-width="3" fill="none" stroke-linecap="round" opacity="0.85">
    <path d="M820 105 q7 -7 14 0 q7 -7 14 0"/>
    <path d="M870 82 q6 -6 12 0 q6 -6 12 0"/>
  </g>""".format(c=CREAM)


def centered_segments(segments, y, size, ls, cx=600):
    """Left-aligned <text> elements for (text, fill) segments, centred as a
    group. (cairosvg mis-positions tspans inside a text-anchor=middle text.)
    Liberation Mono is monospace: every char is 0.6em wide, so widths are
    exact without measuring."""
    char_w = size * 0.6
    widths = [char_w * len(t) + ls * max(len(t) - 1, 0) for t, _ in segments]
    x = cx - sum(widths) / 2
    parts = []
    for (t, fill), w in zip(segments, widths):
        parts.append(
            f'<text x="{x:.1f}" y="{y}" font-family="{MONO}" font-size="{size}" '
            f'letter-spacing="{ls}" fill="{fill}">{t}</text>')
        x += w + ls
    return "\n    ".join(parts)


# ---------------------------------------------------------------- Pip art
def pip_cells(state, cx, cy, scale=1.4):
    """Pip's pixel cells, rendered from pet.py's grids in pet.svg's own
    coordinate space, then scaled/translated so the creature is centred
    at (cx, cy). Returns SVG <rect> elements as one string."""
    palette = dict(pet.PALETTE)
    if state["stage"] == "evolved":
        palette.update(pet.EVOLVED_OVERRIDE)
    cells = []  # (x, y, fill) in pet.svg coords
    for row, line in enumerate(pet.BODIES[state["stage"]]):
        for col, ch in enumerate(line):
            if ch != "." and ch in palette:
                cells.append((16 + col * 10, 40 + row * 10, palette[ch]))
    face_cell, face_y = pet.FACE_STYLE[state["stage"]]
    face_x = 106 - 6 * face_cell
    for row, line in enumerate(pet.FACES[state["mood"]]):
        for col, ch in enumerate(line):
            if ch != "." and ch in palette:
                cells.append((face_x + col * face_cell, face_y + row * face_cell,
                              palette[ch]))
    xs = [x for x, _, _ in cells]
    ys = [y for _, y, _ in cells]
    # Face cells are smaller than body cells; approximate each cell as 10px
    # for the bounding box (the visual centre is what matters).
    bx = (min(xs) + max(xs) + 10) / 2
    by = (min(ys) + max(ys) + 10) / 2
    rects = []
    for x, y, fill in cells:
        nx = cx + (x + 5 - bx) * scale
        ny = cy + (y + 5 - by) * scale
        rects.append(
            f'<rect x="{nx:.1f}" y="{ny:.1f}" width="{10 * scale:.1f}" '
            f'height="{10 * scale:.1f}" fill="{fill}"/>')
    return "\n    ".join(rects)


def quote_lines(streak):
    if streak >= 2:
        return (f"\u201cPip says: commits are food. {streak} days in a",
                "row \u2014 keep them coming.\u201d")
    if streak == 1:
        return ("\u201cPip says: commits are food. 1 day in a",
                "row \u2014 keep them coming.\u201d")
    return ("\u201cPip says: commits are food. No streak",
            "yet \u2014 keep them coming.\u201d")


# ---------------------------------------------------------------- sections
def hero_svg():
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="542" viewBox="0 0 1200 542">
  <rect width="1200" height="542" fill="{BG}"/>
  {STARS}
  {BIRDS}
  <text x="80" y="72" font-family="{MONO}" font-size="17" letter-spacing="5" fill="{AMBER}">ITAHARI · NEPAL · 26.66° N, 87.27° E</text>
  <text x="80" y="192" font-family="{SANS}" font-size="112" font-weight="800" letter-spacing="1" fill="{CREAM}">BUILT IN</text>
  <text x="80" y="302" font-family="{SANS}" font-size="112" font-weight="800" letter-spacing="1" fill="{CREAM}">THE <tspan fill="{RED}">FOOTHILLS.</tspan></text>
  <g font-family="{SANS}" font-size="21" fill="#EDE8D8">
    <text x="80" y="342">Aayush \u201cLowkey\u201d Budhathoki \u2014 Creative Developer &amp; Backend Engineer.</text>
    <text x="80" y="370">Freelance since September 2024, open to remote work. I design and build</text>
    <text x="80" y="398">web and mobile products end to end, from a desk with the hills in front of it.</text>
  </g>
  <ellipse cx="950" cy="415" rx="68" ry="55" fill="{AMBER}"/>
  <polygon points="0,500 0,462 140,432 280,462 420,412 560,458 700,405 840,458 980,425 1120,458 1200,442 1200,500" fill="#1E3329"/>
  <polygon points="0,500 0,478 180,448 360,480 540,452 720,482 900,452 1080,480 1200,465 1200,500" fill="#122019"/>
  <g fill="#F5F1E6">
    <polygon points="406,424 420,410 434,424 427,418 420,426 413,418"/>
    <polygon points="686,417 700,403 714,417 707,411 700,419 693,411"/>
  </g>
  <rect x="0" y="500" width="1200" height="42" fill="{BAND}"/>
  <text x="80" y="530" font-family="{MONO}" font-size="15" letter-spacing="2" fill="{CREAM}">REACT \u2014 NEXT.JS \u2014 TYPESCRIPT</text>
  <text x="600" y="530" text-anchor="middle" font-family="{MONO}" font-size="15" letter-spacing="2" fill="{CREAM}">NODE \u2014 POSTGRESQL \u2014 PRISMA</text>
  <text x="1120" y="530" text-anchor="end" font-family="{MONO}" font-size="15" letter-spacing="2" fill="{CREAM}">REACT NATIVE \u2014 EXPO</text>
</svg>
"""


def spotlight_svg(state):
    q1, q2 = quote_lines(state["streak"])
    bar_w = int(280 * state["xp_in_level"] / 100)
    pip = pip_cells(state, 940, 145)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="395" viewBox="0 0 1200 395">
  <rect width="1200" height="395" fill="{BG}"/>
  <line x1="730" y1="25" x2="730" y2="395" stroke="{LINE}" stroke-width="1"/>
  <polygon points="88,27 91,34 98,37 91,40 88,47 85,40 78,37 85,34" fill="{AMBER}"/>
  <text x="108" y="45" font-family="{MONO}" font-size="16" letter-spacing="4" fill="{AMBER}">ONE SPOTLIGHT</text>
  <text x="700" y="45" text-anchor="end" font-family="{MONO}" font-size="14" letter-spacing="2" fill="{MUTED}">LIVE SITE</text>
  <text x="80" y="107" font-family="{SANS}" font-size="46" font-weight="800" fill="{CREAM}">BLISSFUL <tspan fill="{RED}">HIMALAYAS</tspan></text>
  <g font-family="{SANS}" font-size="19" fill="{BODY}">
    <text x="80" y="147">A travel platform for a Himalayan tour company \u2014</text>
    <text x="80" y="173">live, with real customers booking real trips. Tours,</text>
    <text x="80" y="199">itineraries and enquiries, built and shipped end to end.</text>
  </g>
  <text x="80" y="227" font-family="{SANS}" font-size="19" fill="{BODY}">Open it and see it running: <tspan font-family="{MONO}" fill="{AMBER}">blissfulhimalayas.com.</tspan></text>
  <g font-family="{MONO}" font-size="14" letter-spacing="1">
    <rect x="80" y="255" width="118" height="30" fill="{AMBER}"/>
    <text x="139" y="275" text-anchor="middle" font-weight="700" fill="{BG}">\u25cf LIVE NOW</text>
    <rect x="208" y="255" width="92" height="30" fill="none" stroke="{AMBER}" stroke-width="1.5"/>
    <text x="254" y="275" text-anchor="middle" fill="{AMBER}">NEXT.JS</text>
    <rect x="310" y="255" width="118" height="30" fill="none" stroke="{AMBER}" stroke-width="1.5"/>
    <text x="369" y="275" text-anchor="middle" fill="{AMBER}">POSTGRESQL</text>
    <rect x="438" y="255" width="168" height="30" fill="none" stroke="{AMBER}" stroke-width="1.5"/>
    <text x="522" y="275" text-anchor="middle" fill="{AMBER}">TRAVEL PLATFORM</text>
  </g>
  <text x="80" y="323" font-family="'Liberation Sans', 'DejaVu Sans', sans-serif" font-size="17" fill="{BODY}">Everything else \u2192 <tspan fill="{AMBER}">lowkeybuilds.dev</tspan> \u00b7 Portfolio \u2192 <tspan fill="{AMBER}">aayushbudhathoki.com.np</tspan></text>
  <text x="760" y="45" font-family="{MONO}" font-size="16" letter-spacing="4" fill="{AMBER}">MASCOT</text>
  <text x="1120" y="45" text-anchor="end" font-family="{MONO}" font-size="14" letter-spacing="2" fill="{MUTED}">OFFICIAL</text>
  <ellipse cx="940" cy="247" rx="85" ry="9" fill="#000000" opacity="0.25"/>
  <g>
    {pip}
  </g>
  <text x="940" y="285" text-anchor="middle" font-family="{SANS}" font-size="28" font-weight="800" fill="{CREAM}">PIP \u2014 LEVEL {state["level"]}</text>
  <g font-family="{SANS}" font-size="17" font-style="italic" fill="{BODY}" text-anchor="middle">
    <text x="940" y="315">{q1}</text>
    <text x="940" y="339">{q2}</text>
  </g>
  <rect x="800" y="355" width="280" height="10" fill="{LINE}"/>
  <rect x="800" y="355" width="{bar_w}" height="10" fill="{TEAL}"/>
  <text x="940" y="385" text-anchor="middle" font-family="{MONO}" font-size="14" letter-spacing="1" fill="{MUTED}">{state["total_commits"]} XP \u00b7 MOOD: {state["mood"].upper()} \u00b7 {state["stage"].upper()} STAGE</text>
</svg>
"""


# Ship log entries, newest first. Add new entries at the top.
# (The ship log used to be real Markdown in README.md, but plain text on the
# page background looked odd between the dark poster panels, so it is a
# poster section again -- one SVG, same look as the rest.)
SHIP_LOG = [
    ("10 DEC 2026", "Pip goes live on the profile",
     "Repo pet v1 \u2014 auto-fed by commits via GitHub Actions, every 6 hours.",
     "SHIPPED"),
    ("09 DEC 2026", "Wave 1.0.3 \u2014 vc22",
     "Camera framing &amp; review fixes. Published to GitHub release + OTA manifest.",
     "RELEASE"),
    ("09 DEC 2026", "muse-client v0.1.0",
     "First public release \u2014 prebuilt binary + AUR package prepared.",
     "RELEASE"),
]


def shiplog_svg():
    row_g = []
    for i, (date, title, desc, tag) in enumerate(SHIP_LOG):
        ty = 90 + i * 75
        dy = ty + 27
        row_g.append(f'''<text x="80" y="{ty}" font-family="{MONO}" font-size="15" fill="{AMBER}">{date}</text>
    <text x="210" y="{ty}" font-family="{SANS}" font-size="20" font-weight="700" fill="{CREAM}">{title}</text>
    <text x="210" y="{dy}" font-family="{SANS}" font-size="16" fill="{MUTED}">{desc}</text>
    <rect x="1005" y="{ty - 22}" width="115" height="30" fill="none" stroke="{AMBER}" stroke-width="1.5"/>
    <text x="1062" y="{ty - 1}" text-anchor="middle" font-family="{MONO}" font-size="13" letter-spacing="1" fill="{AMBER}">{tag}</text>''')
        if i < 2:
            row_g.append(f'<line x1="80" y1="{ty + 45}" x2="1120" y2="{ty + 45}" stroke="{LINE}" stroke-width="1"/>')
    rows_g = "\n    ".join(row_g)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="295" viewBox="0 0 1200 295">
  <rect width="1200" height="295" fill="{BG}"/>
  <line x1="80" y1="0" x2="1120" y2="0" stroke="{LINE}" stroke-width="1"/>
  <text x="80" y="40" font-family="{MONO}" font-size="16" letter-spacing="4" fill="{AMBER}">SHIP LOG</text>
  <text x="1120" y="40" text-anchor="end" font-family="{MONO}" font-size="14" letter-spacing="2" fill="{MUTED}">LATEST FIRST</text>
  {rows_g}
</svg>
"""


def now_svg():
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="180" viewBox="0 0 1200 180">
  <rect width="1200" height="180" fill="{BG}"/>
  <line x1="80" y1="0" x2="1120" y2="0" stroke="{LINE}" stroke-width="1"/>
  <text x="80" y="60" font-family="{SANS}" font-size="46" font-weight="800" fill="{CREAM}">NOW <tspan fill="{RED}">/</tspan></text>
  <g font-family="{SANS}" font-size="20" font-weight="700" fill="{CREAM}">
    <text x="80" y="97">Wave \u2014 camera fixes</text>
    <text x="440" y="97">muse-client \u2014 v0.1.0 out</text>
    <text x="800" y="97">Open for work</text>
  </g>
  <g font-family="{SANS}" font-size="16" fill="{BODY}">
    <text x="80" y="125">Polishing the in-chat camera and video</text>
    <text x="80" y="149">flow for the next build.</text>
    <text x="440" y="125">Tidying the public release and the AUR</text>
    <text x="440" y="149">package.</text>
    <text x="800" y="125">Freelance &amp; remote \u2014 taking on the next</text>
    <text x="800" y="149">web or mobile build.</text>
  </g>
</svg>
"""


def streak_svg(state, repos):
    streak = state["streak"]
    n = min(streak, 21)
    squares = []
    for i in range(n):
        fill = RED if i == n - 1 else AMBER
        squares.append(
            f'<rect x="{80 + i * 18}" y="115" width="14" height="14" fill="{fill}"/>')
    squares_g = "\n    ".join(squares)
    if streak > 0:
        headline = f"{streak}-day <tspan fill=\"{RED}\">streak</tspan>"
        cap1 = f"{n} squares, {streak} days of showing up."
        cap2 = "Today's square is red \u2014 it's still in progress."
    else:
        headline = "No streak yet"
        cap1 = "No squares yet \u2014 commit today to start."
        cap2 = "Pip is waiting for his first square."
    cards = [
        (str(repos), "PUBLIC REPOS", "PROLIFIC BUILDER"),
        (f"{streak}d" if streak > 0 else "\u2014", "STREAK", "CONSISTENCY"),
        (f"L{state['level']}", "PIP KEEPER",
         f"{state['total_commits']} XP \u00b7 {state['mood'].upper()}"),
        ("2024\u2192", "FREELANCE", "SINCE SEP 2024"),
    ]
    card_g = []
    for i, (num, l1, l2) in enumerate(cards):
        x = 640 + (i % 2) * 246
        y = 58 + (i // 2) * 84
        card_g.append(f'''<rect x="{x}" y="{y}" width="232" height="70" fill="none" stroke="{LINE}" stroke-width="1.5"/>
    <text x="{x + 16}" y="{y + 30}" font-family="{SANS}" font-size="24" font-weight="800" fill="{CREAM}">{num}</text>
    <text x="{x + 16}" y="{y + 50}" font-family="{MONO}" font-size="11" letter-spacing="1" fill="{MUTED}">{l1}</text>
    <text x="{x + 16}" y="{y + 65}" font-family="{MONO}" font-size="11" letter-spacing="1" fill="{MUTED}">{l2}</text>''')
    cards_g = "\n    ".join(card_g)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="235" viewBox="0 0 1200 235">
  <rect width="1200" height="235" fill="{BG}"/>
  <line x1="80" y1="0" x2="1120" y2="0" stroke="{LINE}" stroke-width="1"/>
  <text x="80" y="40" font-family="{MONO}" font-size="16" letter-spacing="4" fill="{AMBER}">STREAK</text>
  <text x="560" y="40" text-anchor="end" font-family="{MONO}" font-size="14" letter-spacing="2" fill="{MUTED}">LIVE</text>
  <text x="80" y="95" font-family="{SANS}" font-size="44" font-weight="800" fill="{CREAM}">{headline}</text>
  <g>
    {squares_g}
  </g>
  <g font-family="{MONO}" font-size="15" fill="{MUTED}">
    <text x="80" y="155">{cap1}</text>
    <text x="80" y="177">{cap2}</text>
  </g>
  <line x1="600" y1="20" x2="600" y2="212" stroke="{LINE}" stroke-width="1"/>
  <text x="640" y="40" font-family="{MONO}" font-size="16" letter-spacing="4" fill="{AMBER}">TROPHIES</text>
  <text x="1120" y="40" text-anchor="end" font-family="{MONO}" font-size="14" letter-spacing="2" fill="{MUTED}">CASE</text>
  {cards_g}
</svg>
"""


def footer_svg(state):
    line1 = centered_segments([
        ("A LOWKEY PRODUCTION \u00b7 STARRING ", MUTED),
        ("BLISSFUL HIMALAYAS", AMBER),
        (" \u00b7 WITH ", MUTED),
        ("PIP THE REPO PET", AMBER),
        (f" \u00b7 LEVEL {state['level']} \u00b7 {state['streak']}-DAY STREAK", MUTED),
    ], y=37, size=12, ls=1.5)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="115" viewBox="0 0 1200 115">
  <rect width="1200" height="115" fill="{BG}"/>
  <line x1="80" y1="0" x2="1120" y2="0" stroke="{LINE}" stroke-width="1"/>
  {line1}
  <text x="600" y="65" text-anchor="middle" font-family="{MONO}" font-size="12" letter-spacing="1.5" fill="{MUTED}">LIVE AT BLISSFULHIMALAYAS.COM \u00b7 EVERYTHING ELSE AT LOWKEYBUILDS.DEV \u00b7 PORTFOLIO AT AAYUSHBUDHATHOKI.COM.NP</text>
  <text x="600" y="93" text-anchor="middle" font-family="{MONO}" font-size="12" letter-spacing="1.5" fill="{MUTED}">OPEN TO REMOTE WORK WORLDWIDE \u00b7 MADE IN ITAHARI, NEPAL</text>
</svg>
"""


# ---------------------------------------------------------------- data
def fetch_public_repos(token):
    result = pet._get_json(f"https://api.github.com/users/{USERNAME}", token=token)
    return int(result["public_repos"])


def fetch_state(token):
    total, active_days = pet.fetch_activity(token)
    return pet.compute_state(total, active_days)


# ---------------------------------------------------------------- main
def main():
    parser = argparse.ArgumentParser(description="Rebuild the poster section SVGs.")
    parser.add_argument("--mock", nargs=4, type=int,
                        metavar=("COMMITS", "STREAK", "DAYS_AGO", "REPOS"),
                        help="test render with fake numbers instead of the GitHub API")
    args = parser.parse_args()

    if args.mock:
        total, streak, days_ago, repos = args.mock
        from datetime import date, timedelta
        today = date.today()
        active_days = {}
        for i in range(max(streak, 1)):
            d = today - timedelta(days=(0 if days_ago == 0 else days_ago) + i)
            active_days[d.isoformat()] = 1
        state = pet.compute_state(total, active_days)
    else:
        token = os.environ.get("GITHUB_TOKEN")
        try:
            state = fetch_state(token)
            repos = fetch_public_repos(token)
        except Exception as exc:  # noqa: BLE001 -- keep old SVGs on failure
            print(f"Could not fetch live data ({exc}); leaving poster SVGs as-is",
                  file=sys.stderr)
            return 0

    sections = {
        "hero.svg": hero_svg(),
        "spotlight.svg": spotlight_svg(state),
        "now.svg": now_svg(),
        "shiplog.svg": shiplog_svg(),
        "streak.svg": streak_svg(state, repos),
        "footer.svg": footer_svg(state),
    }
    for name, svg in sections.items():
        path = os.path.join(OUT_DIR, name)
        try:
            with open(path, encoding="utf-8") as fh:
                old = fh.read()
        except FileNotFoundError:
            old = None
        if old != svg:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(svg)
            print(f"{name} updated")
        else:
            print(f"{name} unchanged")
    print(f"poster built: Pip level {state['level']} ({state['stage']}), "
          f"{state['mood']}, {state['streak_label']}, {state['total_commits']} XP, "
          f"{repos} public repos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

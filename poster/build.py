#!/usr/bin/env python3
"""Build the profile poster's per-section SVGs (03 Poster).

The poster is split into one SVG per section so a section can be updated
without redrawing everything:

    poster/hero.svg         static: eyebrow, headline, intro, mountains, band
    poster/spotlight.svg    spotlight + Pip mascot (live: level / XP / streak)
    poster/now.svg          live: the two most recently active projects
    poster/projects.svg     static: heading for the project cards
    poster/project-N.svg    live: one card per project, each its own link
    poster/shiplog.svg      live: latest release or merged work per project
    poster/streak.svg       live: streak / repos / releases / XP
    poster/footer.svg       billing footer (live: level / streak)

It also rewrites the block between the poster markers in README.md, so card
links and image descriptions always match what the images show.

A GitHub Action runs this every 6 hours and on push (see
.github/workflows/poster.yml). Activity numbers come from pet.py's helpers and
project data from projects.py -- to hide a repo, rename one or add a milestone,
edit the settings at the top of projects.py. On any fetch failure nothing is
written: the old poster stays up and the run shows a warning.

Usage:
    python3 poster/build.py             # live fetch, write poster/ + README.md
    python3 poster/build.py --strict    # same, but exit 1 if the fetch fails
    python3 poster/build.py --mock 780 21 0 46 12
                                        # test: 780 XP, 21-day streak, active
                                        # today, 46 public repos, 12 releases.
                                        # Leaves the project sections alone.
"""

import argparse
import os
import sys
from html import escape

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pet  # noqa: E402  (repo-root pet.py: activity fetch + Pip art)
import projects as live  # noqa: E402  (poster/projects.py: project data)

USERNAME = "Aayush0966"
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
README = os.path.join(OUT_DIR, "..", "README.md")
README_START, README_END = "<!-- poster:start -->", "<!-- poster:end -->"

CARD_COUNT = 6  # keep it even: cards sit two to a row
LOG_ROWS = 5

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
            f'letter-spacing="{ls}" fill="{fill}" xml:space="preserve">{t}</text>')
        x += w + ls
    return "\n    ".join(parts)


# Liberation Sans / Arial advance widths for ASCII 32-126, in 1/1000 em. SVG
# text doesn't wrap itself, so live text is measured and broken here.
_WIDTHS = [
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278,
    278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584,
    584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556,
    833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278,
    278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222,
    500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500,
    500, 334, 260, 334, 584]


def text_width(text, size, bold=False):
    units = sum(_WIDTHS[ord(c) - 32] if " " <= c <= "~" else 1000 for c in text)
    return units * size / 1000 * (1.08 if bold else 1)


def fit_lines(text, size, width, lines, bold=False):
    """Wrap text to at most `lines` lines, ending in an ellipsis if it is cut."""
    out, words = [], text.split()
    while words and len(out) < lines:
        n = 1
        while n < len(words) and \
                text_width(" ".join(words[:n + 1]), size, bold) <= width:
            n += 1
        out.append(" ".join(words[:n]))
        words = words[n:]
    for i, line in enumerate(out):
        cut_off = words and i == len(out) - 1
        if not cut_off and text_width(line, size, bold) <= width:
            continue
        while line and text_width(line + "\u2026", size, bold) > width:
            head, _, _ = line.rpartition(" ")
            line = head or line[:-1]
        out[i] = line.rstrip(" ,;:\u2014-") + "\u2026"
    return out


def text_lines(lines, x, y, step):
    return "\n    ".join(f'<text x="{x}" y="{y + i * step}">{escape(line)}</text>'
                         for i, line in enumerate(lines))


def short_date(when, year=True):
    return when.astimezone(live.NPT).strftime("%d %b %Y" if year else "%d %b").upper()


# ---------------------------------------------------------------- Pip art
def pip_cells(state, cx, cy, scale=1.4):
    """Pip's pixel cells, rendered from pet.py's grids in pet.svg's own
    coordinate space, then scaled/translated so the creature is centred
    at (cx, cy). Returns SVG <rect> elements as one string."""
    palette = dict(pet.PALETTE)
    if state["stage"] == "evolved":
        palette.update(pet.EVOLVED_OVERRIDE)
    cells = []  # (x, y, cell size, fill) in pet.svg coords
    for row, line in enumerate(pet.BODIES[state["stage"]]):
        for col, ch in enumerate(line):
            if ch != "." and ch in palette:
                cells.append((16 + col * 10, 40 + row * 10, 10, palette[ch]))
    face_cell, face_y = pet.FACE_STYLE[state["stage"]]
    face_x = 106 - 6 * face_cell
    for row, line in enumerate(pet.FACES[state["mood"]]):
        for col, ch in enumerate(line):
            if ch != "." and ch in palette:
                cells.append((face_x + col * face_cell, face_y + row * face_cell,
                              face_cell, palette[ch]))
    bx = (min(x for x, _, _, _ in cells) + max(x + c for x, _, c, _ in cells)) / 2
    by = (min(y for _, y, _, _ in cells) + max(y + c for _, y, c, _ in cells)) / 2
    rects = []
    for x, y, cell, fill in cells:
        nx = cx + (x - bx) * scale
        ny = cy + (y - by) * scale
        rects.append(
            f'<rect x="{nx:.1f}" y="{ny:.1f}" width="{cell * scale:.1f}" '
            f'height="{cell * scale:.1f}" fill="{fill}"/>')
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
    pip = pip_cells(state, 940, 152)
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
  <g shape-rendering="crispEdges">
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


# The ship log used to be real Markdown in README.md, but plain text on the
# page background looked odd between the dark poster panels, so it is a
# poster section again -- one SVG, same look as the rest.
def shiplog_svg(entries):
    row_g = []
    for i, entry in enumerate(entries):
        ty = 90 + i * 75
        title = fit_lines(entry.title, 20, 770, 1, bold=True)[0]
        desc = (fit_lines(entry.text, 16, 770, 1) or [""])[0]
        row_g.append(f'''<text x="80" y="{ty}" font-family="{MONO}" font-size="15" fill="{AMBER}">{short_date(entry.when)}</text>
    <text x="210" y="{ty}" font-family="{SANS}" font-size="20" font-weight="700" fill="{CREAM}">{escape(title)}</text>
    <text x="210" y="{ty + 27}" font-family="{SANS}" font-size="16" fill="{MUTED}">{escape(desc)}</text>
    <rect x="1005" y="{ty - 22}" width="115" height="30" fill="none" stroke="{AMBER}" stroke-width="1.5"/>
    <text x="1062" y="{ty - 1}" text-anchor="middle" font-family="{MONO}" font-size="13" letter-spacing="1" fill="{AMBER}">{escape(entry.tag)}</text>''')
        if i < len(entries) - 1:
            row_g.append(f'<line x1="80" y1="{ty + 45}" x2="1120" y2="{ty + 45}" stroke="{LINE}" stroke-width="1"/>')
    rows_g = "\n    ".join(row_g)
    height = 70 + 75 * len(entries)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{height}" viewBox="0 0 1200 {height}">
  <rect width="1200" height="{height}" fill="{BG}"/>
  <line x1="80" y1="0" x2="1120" y2="0" stroke="{LINE}" stroke-width="1"/>
  <text x="80" y="40" font-family="{MONO}" font-size="16" letter-spacing="4" fill="{AMBER}">SHIP LOG</text>
  <text x="1120" y="40" text-anchor="end" font-family="{MONO}" font-size="14" letter-spacing="2" fill="{MUTED}">LATEST FIRST</text>
  {rows_g}
</svg>
"""


def now_title(project):
    return f"{project.name} \u2014 v{project.version}" if project.version else project.name


def now_svg(active):
    columns = [(now_title(p), p.working_on) for p in active]
    columns.append(("Open for work", "Freelance & remote \u2014 taking on the next "
                                     "web or mobile build."))
    titles, bodies = [], []
    for i, (title, body) in enumerate(columns):
        x = 80 + i * 360
        titles.append(text_lines(fit_lines(title, 20, 320, 1, bold=True), x, 97, 0))
        bodies.append(text_lines(fit_lines(body, 16, 320, 2), x, 125, 24))
    titles_g = "\n    ".join(titles)
    bodies_g = "\n    ".join(bodies)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="180" viewBox="0 0 1200 180">
  <rect width="1200" height="180" fill="{BG}"/>
  <line x1="80" y1="0" x2="1120" y2="0" stroke="{LINE}" stroke-width="1"/>
  <text x="80" y="60" font-family="{SANS}" font-size="46" font-weight="800" fill="{CREAM}">NOW <tspan fill="{RED}">/</tspan></text>
  <g font-family="{SANS}" font-size="20" font-weight="700" fill="{CREAM}">
    {titles_g}
  </g>
  <g font-family="{SANS}" font-size="16" fill="{BODY}">
    {bodies_g}
  </g>
</svg>
"""


def projects_heading_svg():
    # Not shorter than this: on a phone it would drop below the page's line
    # height and leave a gap between the panels.
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="90" viewBox="0 0 1200 90">
  <rect width="1200" height="90" fill="{BG}"/>
  <line x1="80" y1="0" x2="1120" y2="0" stroke="{LINE}" stroke-width="1"/>
  <text x="80" y="50" font-family="{MONO}" font-size="16" letter-spacing="4" fill="{AMBER}">PROJECTS</text>
  <text x="1120" y="50" text-anchor="end" font-family="{MONO}" font-size="14" letter-spacing="2" fill="{MUTED}">RECENTLY ACTIVE</text>
</svg>
"""


def link_label(project):
    return project.link.split("://", 1)[1].removeprefix("www.").rstrip("/")


def project_svg(project, right):
    """One half-width card. The left and right cards are inset differently so
    a pair lines up with the full-width panels above and below."""
    x = 10 if right else 80
    name = fit_lines(project.name, 22, 330, 1, bold=True)[0]
    desc = text_lines(fit_lines(project.description, 16, 470, 2), x + 20, 64, 22)
    label = link_label(project)
    if len(label) > 44:
        label = label[:43] + "\u2026"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="600" height="150" viewBox="0 0 600 150">
  <rect width="600" height="150" fill="{BG}"/>
  <rect x="{x}" y="1" width="510" height="130" fill="none" stroke="{LINE}" stroke-width="1.5"/>
  <text x="{x + 20}" y="36" font-family="{SANS}" font-size="22" font-weight="700" fill="{CREAM}">{escape(name)}</text>
  <text x="{x + 490}" y="34" text-anchor="end" font-family="{MONO}" font-size="12" letter-spacing="1" fill="{MUTED}">{escape(project.language.upper())}</text>
  <g font-family="{SANS}" font-size="16" fill="{BODY}">
    {desc}
  </g>
  <text x="{x + 20}" y="115" font-family="{MONO}" font-size="13" fill="{AMBER}">{escape(label)} \u2192</text>
  <text x="{x + 490}" y="115" text-anchor="end" font-family="{MONO}" font-size="12" letter-spacing="1" fill="{MUTED}">{short_date(project.active, year=False)}</text>
</svg>
"""


def streak_svg(state, repos, releases):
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
        (str(repos), "PUBLIC REPOS", "ON GITHUB"),
        (str(releases), "RELEASES", "LAST 30 DAYS"),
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


# ---------------------------------------------------------------- README
def readme_block(state, repos, releases, projects, cards, log):
    """The poster's HTML. Two half-width cards only stay on one row if there
    is no whitespace between them, and align="top" closes the gaps between
    panels."""
    def img(name, alt, width="100%"):
        return (f'<img align="top" src="poster/{name}" '
                f'alt="{escape(alt, quote=True)}" width="{width}"/>')

    active = "; ".join(f"{now_title(p)}: {p.working_on}" for p in projects)
    shipped = "; ".join(f"{e.title} ({short_date(e.when)})" for e in log)
    rows = [
        img("hero.svg", "Aayush Budhathoki \u2014 Built in the Foothills. Creative "
                        "Developer & Backend Engineer, Itahari, Nepal."),
        '<a href="https://blissfulhimalayas.com">'
        + img("spotlight.svg", "Spotlight: Blissful Himalayas \u2014 a travel platform for "
                               "the Himalayas, live now. Mascot: Pip the repo pet, "
                               f"Level {state['level']}.") + "</a>",
        img("now.svg", f"Now: {active}; open for freelance and remote work."),
        img("projects.svg", "Projects, most recently active first."),
    ]
    links = [f'<a href="{escape(p.link, quote=True)}">'
             + img(f"project-{i}.svg", f"{p.name}: {p.description}", "50%") + "</a>"
             for i, p in enumerate(cards, 1)]
    rows += ["".join(links[i:i + 2]) for i in range(0, len(links), 2)]
    rows += [
        img("shiplog.svg", f"Ship log: {shipped}."),
        img("streak.svg", f"{state['streak_label']}. {repos} public repos, {releases} "
                          f"releases in the last 30 days, Pip keeper Level "
                          f"{state['level']}, freelancing since 2024."),
        img("footer.svg", "A Lowkey production \u2014 starring Blissful Himalayas, with "
                          "Pip the repo pet."),
    ]
    return "\n".join([
        README_START,
        "<!-- Generated by poster/build.py: edits between these markers are overwritten. -->",
        '<div align="center">', *rows, "</div>", README_END])


def updated_readme(block):
    with open(README, encoding="utf-8") as fh:
        text = fh.read()
    before, start, rest = text.partition(README_START)
    _, end, after = rest.partition(README_END)
    if not start or not end:
        raise SystemExit(f"README.md needs {README_START} and {README_END} markers")
    return before + block + after


# ---------------------------------------------------------------- main
def write_if_changed(path, content):
    try:
        with open(path, encoding="utf-8") as fh:
            old = fh.read()
    except FileNotFoundError:
        old = None
    if old != content:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
    print(f"{os.path.basename(path)} {'unchanged' if old == content else 'updated'}")


def main():
    parser = argparse.ArgumentParser(description="Rebuild the poster section SVGs.")
    parser.add_argument("--mock", nargs=5, type=int,
                        metavar=("COMMITS", "STREAK", "DAYS_AGO", "REPOS", "RELEASES"),
                        help="test render with fake numbers instead of the GitHub API")
    parser.add_argument("--strict", action="store_true",
                        help="exit 1 if live data can't be fetched")
    args = parser.parse_args()

    projects = []
    if args.mock:
        total, streak, days_ago, repos, releases = args.mock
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
            projects = live.fetch_projects(token)
            if not projects:
                raise RuntimeError("no public projects found")
        except Exception as exc:  # noqa: BLE001 -- keep old SVGs on failure
            # "::warning::" makes GitHub show this on the run's summary page.
            print(f"::warning::Poster not updated, could not fetch live data ({exc})")
            return 1 if args.strict else 0
        releases = sum(p.releases_30d for p in projects)

    sections = {
        "hero.svg": hero_svg(),
        "spotlight.svg": spotlight_svg(state),
        "projects.svg": projects_heading_svg(),
        "streak.svg": streak_svg(state, repos, releases),
        "footer.svg": footer_svg(state),
    }
    if projects:
        now = projects[:2]
        cards = projects[:min(CARD_COUNT, len(projects) // 2 * 2)]
        log = live.ship_log(projects, LOG_ROWS)
        sections["now.svg"] = now_svg(now)
        sections["shiplog.svg"] = shiplog_svg(log)
        for i, project in enumerate(cards, 1):
            sections[f"project-{i}.svg"] = project_svg(project, right=i % 2 == 0)
        write_if_changed(README, updated_readme(
            readme_block(state, repos, releases, now, cards, log)))
        for entry in log:
            print(f"  {short_date(entry.when)}  {entry.title}: {entry.text}")
    for name, svg in sections.items():
        write_if_changed(os.path.join(OUT_DIR, name), svg)
    print(f"poster built: Pip level {state['level']} ({state['stage']}), "
          f"{state['mood']}, {state['streak_label']}, {state['total_commits']} XP, "
          f"{repos} public repos, {releases} releases in 30 days")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

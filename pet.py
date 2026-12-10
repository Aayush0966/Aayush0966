#!/usr/bin/env python3
"""Pip -- the repo pet for Aayush0966's GitHub profile README.

A GitHub Action runs this script every few hours. It asks the GitHub API
how active Aayush has been lately, works out Pip's state, and redraws
pet.svg -- a little card the profile README embeds.

    XP / level : total public commits authored (GitHub search API)
    Mood       : days since last contribution (GraphQL contribution calendar)
    Streak     : consecutive active days ending today/yesterday
    Stage      : level 1 = egg, 2-4 = baby, 5-9 = grown, 10+ = evolved

The pet's own update commits are made by github-actions[bot], so they never
count towards XP -- Pip can't feed itself.

Art is hand-drawn pixel maps: one body grid per stage, one face patch per
mood. The renderer turns them into SVG rects.

Usage:
    python3 pet.py              # live: fetch from GitHub, rewrite pet.svg
    python3 pet.py --mock 777 8 0   # test render: 777 commits, 8-day streak,
                                    # last contribution today (0 days ago)
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

USERNAME = "Aayush0966"
PET_NAME = "Pip"
SVG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pet.svg")

# ---------------------------------------------------------------- pixel art
# Body grids: 18 cols x 14 rows. '.' transparent, '#' outline, 'B' body,
# 'D' dark shade, 'L' light highlight, 'H' horn.
BODIES = {
    "egg": [
        "......######......",
        ".....#BBBBBB#.....",
        "....#BBBBBBBB#....",
        "....#BLBBBBBB#....",
        "...#BBBBBBBBBB#...",
        "...#BBBBBBBBBB#...",
        "...#BBDBBBDBBB#...",
        "...#BBBBBBBBBB#...",
        "...#BBBBDBBBBB#...",
        "....#BBBBBBBB#....",
        ".....#BBBBBB#.....",
        "......######......",
        "..................",
        "..................",
    ],
    "baby": [
        "..................",
        "..................",
        ".....########.....",
        "....#BBBBBBBB#....",
        "...#BBBBBBBBBB#...",
        "...#BLBBBBBBB#....",
        "...#BBBBBBBBBB#...",
        "...#BBBBBBBBBB#...",
        "...#BBBBBBBBBB#...",
        "...#BDBBBBBDB#....",
        "....#BBBBBBBB#....",
        ".....########.....",
        "..................",
        "..................",
    ],
    "grown": [
        "..................",
        "......######......",
        "....##BBBBBB##....",
        "...#BBBBBBBBBB#...",
        "..#BBBBBBBBBBBB#..",
        "..#BLBBBBBBBBBB#..",
        "..#BBBBBBBBBBBB#..",
        "..#BBBBBBBBBBBB#..",
        "..#BBBBBBBBBBBB#..",
        "..#BBBBBBBBBBBB#..",
        "..#BDBBBBBBBDB#..",
        "...#BBBBBBBBBB#...",
        "....##########....",
        "..................",
    ],
    "evolved": [
        ".....HH....HH.....",
        ".....HH....HH.....",
        "......######......",
        "....##BBBBBB##....",
        "...#BBBBBBBBBB#...",
        "..#BBBBBBBBBBBB#..",
        "..#BLBBBBBBBBBB#..",
        ".#BBBBBBBBBBBBBB#.",
        ".#BBBBBBBBBBBBBB#.",
        ".#BBBBBBBBBBBBBB#.",
        ".#BBBBBBBBBBBBBB#.",
        "..#BDBBBBBBBDB#..",
        "...############...",
        "..................",
    ],
}

# Face patches: 12 cols x 6 rows. 'E' eye, 'W' eye glint, 'M' mouth,
# 'T' tear, '.' transparent. Rendered at a per-stage cell size so the face
# stays in proportion to the body (see FACE_STYLE).
FACES = {
    "happy": [
        "............",
        "..WE....WE..",
        "..EE....EE..",
        "..EE....EE..",
        "....M..M....",
        ".....MM.....",
    ],
    "neutral": [
        "............",
        "..EE....EE..",
        "..EE....EE..",
        "..EE....EE..",
        "............",
        "....MMMM....",
    ],
    "sad": [
        "............",
        "..EE....EE..",
        "..EW....EWT.",
        "..EE....EE..",
        "....MMMM....",
        "....M..M....",
    ],
    "sleeping": [
        "............",
        "............",
        "..EEE..EEE..",
        "............",
        "............",
        ".....MM.....",
    ],
}

# Per stage: (face cell size in px, face top y in px). The face is centered
# horizontally on the body (body centre x = 106). Smaller stages get a
# smaller face so it never hangs off the body's edge.
FACE_STYLE = {"egg": (8, 78), "baby": (8, 82), "grown": (10, 78), "evolved": (11, 84)}

PALETTE = {
    "#": "#101820",  # outline
    "B": "#3ec6b0",  # body
    "D": "#279e8d",  # dark shade
    "L": "#8ce8d8",  # highlight
    "H": "#1f8a7a",  # horn
    "E": "#14202e",  # eye
    "W": "#ffffff",  # eye glint
    "M": "#14202e",  # mouth
    "T": "#6ec1ff",  # tear
}

# Evolved Pip is a slightly deeper teal.
EVOLVED_OVERRIDE = {"B": "#35b5a3", "D": "#258a7c", "L": "#7fe0cf"}

MOOD_COLORS = {
    "happy": "#3fb950",
    "neutral": "#d29922",
    "sad": "#f85149",
    "sleeping": "#8b949e",
}

# ---------------------------------------------------------------- activity


def _get_json(url, token=None, method="GET", payload=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "repo-pet",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, headers=headers, method=method, data=data)
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.load(resp)


def fetch_activity_graphql(token):
    """Recent contribution days via GraphQL (authoritative: same data as the
    profile contribution graph). Returns {date: contribution_count}."""
    today = date.today()
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }
    """
    variables = {
        "login": USERNAME,
        "from": (today - timedelta(days=30)).isoformat() + "T00:00:00Z",
        "to": today.isoformat() + "T23:59:59Z",
    }
    result = _get_json(
        "https://api.github.com/graphql",
        token=token,
        method="POST",
        payload={"query": query, "variables": variables},
    )
    if "errors" in result:
        raise RuntimeError(f"GraphQL errors: {result['errors']}")
    weeks = result["data"]["user"]["contributionsCollection"][
        "contributionCalendar"
    ]["weeks"]
    days = {}
    for week in weeks:
        for day in week["contributionDays"]:
            days[day["date"]] = day["contributionCount"]
    return days


def fetch_total_commits(token):
    """Lifetime public commits authored (search API total_count)."""
    result = _get_json(
        f"https://api.github.com/search/commits?q=author:{USERNAME}&per_page=1",
        token=token,
    )
    return int(result["total_count"])


def fetch_activity_rest(token):
    """Fallback: push days from the public events API."""
    events = _get_json(
        f"https://api.github.com/users/{USERNAME}/events?per_page=100",
        token=token,
    )
    days = {}
    for event in events:
        if event["type"] == "PushEvent":
            day = event["created_at"][:10]
            days[day] = days.get(day, 0) + 1
    return days


def fetch_activity(token):
    """Returns (total_commits, {date: count}) or raises on total failure."""
    total = fetch_total_commits(token)
    try:
        return total, fetch_activity_graphql(token)
    except Exception as exc:  # noqa: BLE001 -- GraphQL is best-effort
        print(f"GraphQL failed ({exc}); falling back to events API", file=sys.stderr)
        return total, fetch_activity_rest(token)


# ---------------------------------------------------------------- state


def compute_state(total_commits, active_days):
    today = date.today()
    active = {
        date.fromisoformat(d) for d, count in active_days.items() if count > 0
    }
    last_active = max(active) if active else None
    days_since = (today - last_active).days if last_active else 99

    # Streak: consecutive active days ending today, else ending yesterday.
    streak = 0
    cursor = today if today in active else today - timedelta(days=1)
    while cursor in active:
        streak += 1
        cursor -= timedelta(days=1)

    level = total_commits // 100 + 1
    xp_in_level = total_commits % 100
    if level == 1:
        stage = "egg"
    elif level <= 4:
        stage = "baby"
    elif level <= 9:
        stage = "grown"
    else:
        stage = "evolved"

    if days_since == 0:
        mood = "happy"
    elif days_since <= 2:
        mood = "neutral"
    elif days_since <= 6:
        mood = "sad"
    else:
        mood = "sleeping"

    if days_since == 0:
        last_label = "Last commit today"
    elif days_since == 1:
        last_label = "Last commit yesterday"
    elif days_since < 90:
        last_label = f"Last commit {days_since} days ago"
    else:
        last_label = "Last commit a while ago"

    streak_label = f"{streak}-day streak" if streak > 0 else "No active streak"
    return {
        "total_commits": total_commits,
        "level": level,
        "xp_in_level": xp_in_level,
        "stage": stage,
        "mood": mood,
        "streak": streak,
        "streak_label": streak_label,
        "last_label": last_label,
        "days_since": days_since,
        "updated": datetime.now(timezone.utc).strftime("%b %d"),
    }


# ---------------------------------------------------------------- rendering


def _grid_rects(grid, palette, ox, oy, cell):
    rects = []
    for row, line in enumerate(grid):
        for col, ch in enumerate(line):
            if ch == ".":
                continue
            fill = palette.get(ch)
            if not fill:
                continue
            rects.append(
                f'<rect x="{ox + col * cell}" y="{oy + row * cell}" '
                f'width="{cell}" height="{cell}" fill="{fill}"/>'
            )
    return "\n".join(rects)


def render_svg(state):
    palette = dict(PALETTE)
    if state["stage"] == "evolved":
        palette.update(EVOLVED_OVERRIDE)

    cell = 10
    grid_x, grid_y = 16, 40  # creature box inside the card
    body = _grid_rects(BODIES[state["stage"]], palette, grid_x, grid_y, cell)
    face_cell, face_y = FACE_STYLE[state["stage"]]
    face_x = 106 - 6 * face_cell  # centre the 12-wide face on the body
    face = _grid_rects(FACES[state["mood"]], palette, face_x, face_y, face_cell)

    # Sleeping: a little "z Z" floating above the creature.
    zzz = ""
    if state["mood"] == "sleeping":
        zzz = (
            '<text x="174" y="50" font-family="Segoe UI, Helvetica, Arial, sans-serif"'
            ' font-size="22" font-weight="bold" fill="#8b949e"'
            ' transform="rotate(-14 174 50)">z Z</text>'
        )

    mood = state["mood"]
    mood_color = MOOD_COLORS[mood]
    xp_pct = state["xp_in_level"]  # 0-99 of 100 XP per level
    bar_w = int(320 * xp_pct / 100)

    badges = [
        (mood_color, mood.capitalize()),
        ("#d29922", state["streak_label"]),
    ]
    # Badge widths: ~7.2px per char at 12.5px font + dot + padding.
    badge_svg = []
    bx = 216
    for color, label in badges:
        w = int(16 + 10 + len(label) * 7.2)
        badge_svg.append(
            f'<rect x="{bx}" y="136" width="{w}" height="26" rx="13" '
            f'fill="#161b22" stroke="#30363d"/>'
            f'<circle cx="{bx + 14}" cy="149" r="4" fill="{color}"/>'
            f'<text x="{bx + 24}" y="153" font-family="Segoe UI, Helvetica, Arial, sans-serif"'
            f' font-size="12.5" fill="#e6edf3">{label}</text>'
        )
        bx += w + 8

    return f"""<svg width="560" height="220" viewBox="0 0 560 220" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{PET_NAME} the repo pet: level {state["level"]}, {mood}, {state["streak_label"]}">
  <title>{PET_NAME} — Level {state["level"]}, {mood}, {state["streak_label"]}</title>
  <rect x="1" y="1" width="558" height="218" rx="14" fill="#0d1117" stroke="#30363d"/>
  <ellipse cx="106" cy="186" rx="70" ry="8" fill="#000000" opacity="0.25"/>
{body}
{face}
{zzz}
  <text x="216" y="64" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="34" font-weight="bold" fill="#e6edf3">{PET_NAME}</text>
  <rect x="292" y="38" width="92" height="28" rx="14" fill="#12261e" stroke="#2ea043"/>
  <text x="338" y="57" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="15" font-weight="bold" fill="#3fb950" text-anchor="middle">Level {state["level"]}</text>
  <text x="216" y="90" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="13" fill="#8b949e">{state["total_commits"]} XP · {xp_pct} / 100 to level {state["level"] + 1}</text>
  <rect x="216" y="100" width="320" height="12" rx="6" fill="#21262d"/>
  <rect x="216" y="100" width="{bar_w}" height="12" rx="6" fill="#3fb950"/>
{chr(10).join(badge_svg)}
  <text x="216" y="198" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="11" fill="#6e7681">{state["last_label"]} · Updated {state["updated"]}</text>
</svg>
"""


# ---------------------------------------------------------------- main


def main():
    parser = argparse.ArgumentParser(description="Redraw Pip, the repo pet.")
    parser.add_argument("--mock", nargs=3, type=int, metavar=("COMMITS", "STREAK", "DAYS_AGO"),
                        help="test render with fake numbers instead of the GitHub API")
    args = parser.parse_args()

    if args.mock:
        total, streak, days_ago = args.mock
        today = date.today()
        active_days = {}
        if days_ago == 0:
            # Active today: the streak runs to today (at least 1 day).
            for i in range(max(streak, 1)):
                active_days[(today - timedelta(days=i)).isoformat()] = 1
        else:
            # Last contribution days_ago days ago; the streak that ended then
            # was `streak` days long (at least that one day was active).
            for i in range(max(streak, 1)):
                active_days[(today - timedelta(days=days_ago + i)).isoformat()] = 1
        state = compute_state(total, active_days)
    else:
        token = os.environ.get("GITHUB_TOKEN")
        try:
            total, active_days = fetch_activity(token)
        except Exception as exc:  # noqa: BLE001 -- keep the old SVG on failure
            print(f"Could not fetch activity ({exc}); leaving pet.svg as-is",
                  file=sys.stderr)
            return 0
        state = compute_state(total, active_days)

    svg = render_svg(state)
    try:
        with open(SVG_PATH, encoding="utf-8") as fh:
            old = fh.read()
    except FileNotFoundError:
        old = None
    if old != svg:
        with open(SVG_PATH, "w", encoding="utf-8") as fh:
            fh.write(svg)
        print(f"pet.svg updated: {PET_NAME} level {state['level']} ({state['stage']}), "
              f"{state['mood']}, {state['streak_label']}, {state['total_commits']} XP")
    else:
        print(f"pet.svg unchanged: {PET_NAME} level {state['level']} ({state['stage']}), "
              f"{state['mood']}, {state['streak_label']}, {state['total_commits']} XP")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

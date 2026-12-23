"""Live project data for the poster: what is active, and what shipped.

build.py turns this into the Now strip, the project cards and the ship log.
Everything comes from the public GitHub API, so none of it needs editing by
hand when a project moves on. The settings below are the only manual part.

How a project's latest news is picked, best source first:

    1. its newest versioned GitHub release (drafts, pre-releases and rolling
       tags such as "latest" are ignored)
    2. a "Release Wave 1.0.8" style commit, for repos that ship elsewhere
    3. its newest merged pull request
    4. its newest commit that isn't housekeeping
"""

import re
import time
import urllib.error
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from fnmatch import fnmatch

import pet  # repo-root pet.py; build.py puts it on sys.path

# ---------------------------------------------------------------- settings
# Repos that never appear on the poster. Wildcards work. Forks, archived and
# private repos are always left out.
EXCLUDE = ["Aayush0966", "6CS056-*"]

# Nicer names than the repo's own. Anything not listed uses the repo name.
NAMES = {
    "cafeos": "CafeOS",
    "games": "Lowkey Builds",
    "muse-client": "Muse Client",
}

# Used only while a repo has no description on GitHub.
DESCRIPTIONS = {
    "cafeos": "Multi-tenant cafe and restaurant management SaaS",
}

# Milestones GitHub can't see: client launches, private work, talks.
# (date, title, description, tag) -- sorted into the ship log by date.
MILESTONES = [
    ("2026-12-10", "Pip goes live on the profile",
     "Repo pet v1 \u2014 auto-fed by commits via GitHub Actions, every 6 hours.",
     "SHIPPED"),
]

# How many recently pushed repos to look at. Each one costs two API calls.
SCAN_LIMIT = 20

# Dates on the poster are Nepal time.
NPT = timezone(timedelta(hours=5, minutes=45))

# ---------------------------------------------------------------- parsing
CONVENTIONAL = re.compile(r"^(\w+)(?:\([^)]*\))?!?:\s+(.+)$")
HOUSEKEEPING = {"build", "chore", "ci", "deps", "docs", "style", "test", "tests"}
NOISE = re.compile(
    r"^(?:merge|bump|release|revert|wip|initial commit)\b"
    r"|^v?\d+(?:\.\d+)+$"
    r"|\bversion (?:to )?v?\d+\.\d", re.I)
MERGED_PR = re.compile(r"^Merge pull request #\d+(?: from (\S+))?(?::\s*(.+))?$")
SQUASHED_PR = re.compile(r"^(.+) \(#\d+\)$")
RELEASE_TAG = re.compile(r"^(?:[\w.-]+[@/-])?v?(\d+(?:\.\d+)+)$")
RELEASE_COMMIT = re.compile(
    r"^(?:release\b|chore\(release\):).*?\bv?(\d+(?:\.\d+)+)$", re.I)


@dataclass
class Work:
    """One commit or merged pull request worth showing."""
    when: datetime
    text: str
    is_pr: bool


@dataclass
class Release:
    when: datetime
    version: str
    notes: str


@dataclass
class LogEntry:
    when: datetime
    title: str
    text: str
    tag: str


@dataclass
class Project:
    name: str
    description: str
    language: str
    link: str
    version: str  # "" when the project has no versioned releases
    working_on: str
    active: datetime
    log: LogEntry
    releases_30d: int


def parse_time(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def tidy(subject):
    """A commit subject or PR title as a readable phrase, or None if it is
    housekeeping (version bumps, chores, docs, merges)."""
    text = re.sub(r"[`*]|\s+$", "", subject.strip())
    text = re.sub(r"\s+", " ", text)
    if not text or NOISE.search(text):
        return None
    match = CONVENTIONAL.match(text)
    if match:
        if match[1].lower() in HOUSEKEEPING:
            return None
        text = match[2]
    text = text.rstrip(".")
    return text[:1].upper() + text[1:]


def subject_of(commit):
    """(title, is_pr) for a commit. A merge commit stands for its pull
    request, whose title GitHub puts in the body."""
    lines = [ln.strip() for ln in commit["commit"]["message"].splitlines()]
    lines = [ln for ln in lines if ln] or [""]
    merged = MERGED_PR.match(lines[0])
    if merged:
        if "dependabot/" in (merged[1] or ""):
            return "", True
        return merged[2] or (lines[1] if len(lines) > 1 else ""), True
    squashed = SQUASHED_PR.match(lines[0])
    if squashed:
        return squashed[1], True
    return lines[0], False


def work_items(commits, ignore=()):
    """Work worth showing, newest first."""
    items = []
    for commit in commits:
        subject, is_pr = subject_of(commit)
        text = None if subject in ignore else tidy(subject)
        if text:
            when = parse_time(commit["commit"]["committer"]["date"])
            items.append(Work(when, text, is_pr))
    return sorted(items, key=lambda w: w.when, reverse=True)


def bulk_subjects(commits_by_repo):
    """Subjects committed to three or more repos: one chore applied
    everywhere, not news about any single project."""
    seen = Counter()
    for commits in commits_by_repo.values():
        seen.update({subject_of(c)[0] for c in commits})
    return {subject for subject, repos in seen.items() if repos >= 3}


def releases_of(releases, commits):
    """Versioned releases, newest first. Falls back to release commits when
    the repo has no versioned GitHub release."""
    found = []
    for rel in releases:
        tag = RELEASE_TAG.match(rel["tag_name"])
        if tag and not rel["draft"] and not rel["prerelease"]:
            found.append(Release(parse_time(rel["published_at"]), tag[1],
                                 rel["body"] or ""))
    if not found:
        for commit in commits:
            match = RELEASE_COMMIT.match(subject_of(commit)[0])
            if match:
                when = parse_time(commit["commit"]["committer"]["date"])
                found.append(Release(when, match[1], ""))
    return sorted(found, key=lambda r: r.when, reverse=True)


def highlight(notes):
    """The first real line of some release notes, or None. GitHub's generated
    notes list one pull request per bullet, so the rest become "+N more"."""
    items, bullets = [], 0
    for line in notes.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "<!--", "**Full Changelog**")):
            continue
        is_bullet = re.match(r"^[-*+]\s+", line)
        text = re.sub(r"^[-*+]\s+", "", line)
        if "made their first contribution" in text:
            continue
        text = re.sub(r"\s+by @\S+ in https?://\S+$", "", text)
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)  # links -> text
        text = tidy(text)
        if text:
            items.append(text)
            bullets += bool(is_bullet)
    if not items:
        return None
    more = bullets - 1
    return f"{items[0]} \u00b7 +{more} more" if more > 0 else items[0]


def display_name(repo):
    if repo in NAMES:
        return NAMES[repo]
    # "kharcha" -> "Kharcha", but leave "muse-client" and "PRIME-CV" alone.
    return repo.capitalize() if repo.isalpha() and repo.islower() else repo


def link_of(repo):
    """The live site if the repo names one, else the repo itself."""
    home = (repo.get("homepage") or "").strip()
    if home and "://" not in home:
        home = "https://" + home
    return home if home.startswith(("https://", "http://")) else repo["html_url"]


def is_listed(repo):
    if any(repo.get(flag) for flag in ("private", "fork", "archived", "disabled")):
        return False
    return not any(fnmatch(repo["name"], pattern) for pattern in EXCLUDE)


def build_project(repo, commits, releases, ignore, now):
    """A Project, or None if the repo has nothing to show yet."""
    work = work_items(commits, ignore)
    shipped = releases_of(releases, commits)
    if not work and not shipped:
        return None

    name = display_name(repo["name"])
    description = (repo.get("description") or "").strip() \
        or DESCRIPTIONS.get(repo["name"], "")
    if shipped:
        latest = shipped[0]
        before = [w.text for w in work if w.when <= latest.when]
        text = highlight(latest.notes) or (before[0] if before else description)
        log = LogEntry(latest.when, f"{name} v{latest.version}", text, "RELEASE")
    else:
        news = next((w for w in work if w.is_pr), work[0])
        log = LogEntry(news.when, name, news.text, "UPDATE")

    month_ago = now - timedelta(days=30)
    return Project(
        name=name,
        description=description or (work[0].text if work else ""),
        language=repo.get("language") or "",
        link=link_of(repo),
        version=shipped[0].version if shipped else "",
        working_on=work[0].text if work else log.text,
        active=max([log.when] + [w.when for w in work[:1]]),
        log=log,
        releases_30d=sum(r.when >= month_ago for r in shipped),
    )


# ---------------------------------------------------------------- fetching
def _get(path, token):
    """GET with two retries, so one network blip doesn't cost a whole run."""
    for attempt in range(3):
        try:
            return pet._get_json("https://api.github.com" + path, token=token)
        except urllib.error.HTTPError as exc:
            if exc.code == 409 and path.partition("?")[0].endswith("/commits"):
                return []  # the repo has no commits yet
            if exc.code < 500 or attempt == 2:
                raise
        except OSError:
            if attempt == 2:
                raise
        time.sleep(2 * (attempt + 1))


def fetch_projects(token, username=pet.USERNAME):
    """The user's public projects, most recently active first."""
    repos = _get(f"/users/{username}/repos?sort=pushed&per_page=100", token)
    repos = [r for r in repos if is_listed(r)][:SCAN_LIMIT]
    commits, releases = {}, {}
    for repo in repos:
        base = f"/repos/{username}/{repo['name']}"
        commits[repo["name"]] = _get(
            f"{base}/commits?author={username}&per_page=100", token)
        releases[repo["name"]] = _get(f"{base}/releases?per_page=100", token)

    ignore = bulk_subjects(commits)
    now = datetime.now(timezone.utc)
    projects = [build_project(r, commits[r["name"]], releases[r["name"]], ignore, now)
                for r in repos]
    return sorted((p for p in projects if p), key=lambda p: p.active, reverse=True)


def ship_log(projects, limit):
    """Ship log entries, newest first: each project's latest news, so one
    busy repo can't fill the log, plus the milestones."""
    entries = [p.log for p in projects]
    for day, title, text, tag in MILESTONES:
        when = datetime.fromisoformat(day).replace(tzinfo=NPT)
        entries.append(LogEntry(when, title, text, tag))
    return sorted(entries, key=lambda e: e.when, reverse=True)[:limit]

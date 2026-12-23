"""Tests for the poster's live data. Run: python3 -m unittest discover -s poster

The cases are modelled on how the real repos ship: muse-client publishes many
releases a week, wave keeps one rolling "latest" release and marks versions
with commits, cafeos has no releases at all.
"""

import io
import os
import sys
import unittest
import xml.dom.minidom
from contextlib import redirect_stdout
from datetime import datetime, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import build  # noqa: E402
import projects  # noqa: E402

NOW = datetime(2026, 12, 24, tzinfo=timezone.utc)


def commit(message, when="2026-12-23T12:00:00Z"):
    return {"commit": {"message": message, "committer": {"date": when}}}


def release(tag, when="2026-12-23T12:00:00Z", body="", draft=False, prerelease=False):
    return {"tag_name": tag, "published_at": when, "body": body,
            "draft": draft, "prerelease": prerelease}


def repo(name="demo", **extra):
    return {"name": name, "description": "A demo", "homepage": None, "language": "Rust",
            "html_url": f"https://github.com/Aayush0966/{name}", "private": False,
            "fork": False, "archived": False, "disabled": False, **extra}


def project(commits=(), releases=(), ignore=(), **extra):
    return projects.build_project(repo(**extra), list(commits), list(releases), ignore, NOW)


class Subjects(unittest.TestCase):
    def test_housekeeping_is_dropped(self):
        for subject in ("Bump version to 0.2.25 for the next release", "chore(deps): x",
                        "docs: point live link", "Release Wave 1.0.8", "1.1.1",
                        "Initial commit", "Set Kharcha app version to 0.1.13"):
            self.assertIsNone(projects.tidy(subject), subject)

    def test_prefix_is_removed(self):
        self.assertEqual(projects.tidy("fix(calls): bundle `libopus`."), "Bundle libopus")

    def test_merge_commit_uses_the_pr_title(self):
        merged = commit("Merge pull request #8 from me/branch\n\nAdd staff screens")
        self.assertEqual(projects.subject_of(merged), ("Add staff screens", True))
        titled = commit("Merge pull request #3: Limit the words API")
        self.assertEqual(projects.subject_of(titled), ("Limit the words API", True))

    def test_dependabot_merges_are_dropped(self):
        merged = commit("Merge pull request #9 from me/dependabot/npm/x\n\nUpdate x")
        self.assertEqual(projects.work_items([merged]), [])

    def test_same_commit_across_repos_is_not_news(self):
        chore = [commit("feat(analytics): add tracker")]
        bulk = projects.bulk_subjects({"a": chore, "b": chore, "c": chore})
        self.assertEqual(projects.work_items(chore, bulk), [])


class ShipLog(unittest.TestCase):
    def test_release_notes_first_bullet(self):
        notes = ("## What's Changed\n* Savings goals by @me in https://github.com/x/y/pull/1\n"
                 "* Widgets by @me in https://github.com/x/y/pull/2\n\n"
                 "**Full Changelog**: https://github.com/x/y/compare/a...b")
        self.assertEqual(projects.highlight(notes), "Savings goals \u00b7 +1 more")

    def test_empty_notes_fall_back_to_the_last_commit_before_release(self):
        p = project([commit("feat: later work", "2026-12-23T15:00:00Z"),
                     commit("fix: voice calls", "2026-12-23T11:00:00Z")],
                    [release("v0.2.25", body="**Full Changelog**: https://x")])
        self.assertEqual((p.log.title, p.log.text), ("Demo v0.2.25", "Voice calls"))
        self.assertEqual(p.working_on, "Later work")

    def test_rolling_draft_and_test_releases_are_ignored(self):
        p = project([commit("Add x")], [
            release("latest"), release("v2.0.0", draft=True),
            release("v1.9.0", prerelease=True), release("v1.8.0-test.1")])
        self.assertEqual((p.version, p.log.tag), ("", "UPDATE"))

    def test_release_commits_count_when_there_is_no_versioned_release(self):
        p = project([commit("Release Wave 1.0.8"), commit("Round inbox rows")],
                    [release("latest", "2026-12-03T00:00:00Z")])
        self.assertEqual((p.log.title, p.log.text), ("Demo v1.0.8", "Round inbox rows"))

    def test_one_row_per_project_newest_first(self):
        busy = project([], [release(f"v1.0.{i}", f"2026-12-{i:02}T00:00:00Z")
                            for i in range(11, 24)])
        quiet = project([commit("Add y", "2026-12-20T00:00:00Z")], name="quiet")
        log = projects.ship_log([quiet, busy], 5)
        self.assertEqual([e.title for e in log],
                         ["Demo v1.0.23", "Quiet", "Pip goes live on the profile"])
        self.assertEqual(busy.releases_30d, 13)


class Fetching(unittest.TestCase):
    def test_private_forked_and_excluded_repos_never_show(self):
        listing = [repo("open"), repo("secret", private=True), repo("copy", fork=True),
                   repo("old", archived=True), repo("6CS056-Coursework"), repo("Aayush0966")]

        def fake(path, token):
            if path.startswith("/users/"):
                return listing
            return [commit("Add z")] if "/commits" in path else []

        with mock.patch.object(projects, "_get", side_effect=fake):
            self.assertEqual([p.name for p in projects.fetch_projects(None)], ["Open"])

    def test_empty_repo_is_not_an_error(self):
        gone = projects.urllib.error.HTTPError("u", 409, "empty", {}, None)
        with mock.patch.object(projects.pet, "_get_json", side_effect=gone):
            self.assertEqual(projects._get("/repos/a/b/commits?per_page=1", None), [])
            with self.assertRaises(OSError):
                projects._get("/repos/a/b/releases", None)

    def test_failed_fetch_writes_nothing(self):
        with mock.patch.object(build, "fetch_state", side_effect=OSError("down")), \
                mock.patch.object(build, "write_if_changed") as write, \
                mock.patch.object(sys, "argv", ["build.py", "--strict"]), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(build.main(), 1)
        self.assertIn("::warning::", out.getvalue())
        write.assert_not_called()


class Rendering(unittest.TestCase):
    def test_hostile_text_is_escaped(self):
        p = project([commit('Add <script>alert("x")</script> & more')],
                    description='"><img src=x> & co', homepage="javascript:alert(1)")
        for svg in (build.now_svg([p]), build.project_svg(p, True),
                    build.shiplog_svg([p.log])):
            xml.dom.minidom.parseString(svg)
            self.assertNotIn("<script", svg)
        state = build.pet.compute_state(1, {})
        block = build.readme_block(state, 1, 1, [p], [p, p], [p.log])
        self.assertNotIn("<script", block)
        self.assertNotIn("<img src=x", block)
        self.assertNotIn('href="javascript', block)

    def test_long_text_is_cut_to_fit(self):
        for text in ("word " * 60, "x" * 400, "x" * 400 + " tail"):
            lines = build.fit_lines(text, 16, 320, 2)
            self.assertLessEqual(len(lines), 2)
            self.assertIn("\u2026", "".join(lines))
            self.assertTrue(all(build.text_width(ln, 16) <= 320 for ln in lines))
        self.assertEqual(build.fit_lines("short", 16, 320, 2), ["short"])


if __name__ == "__main__":
    unittest.main()

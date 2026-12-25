"""Tests for skills/split-pr/scripts/split_pr.py. Run: python3 -m unittest discover -s tests"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
spec = importlib.util.spec_from_file_location("split_pr", os.path.join(ROOT, "skills", "split-pr", "scripts", "split_pr.py"))
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

NUMBERS = [f"line {n}\n" for n in range(1, 41)]


class Split(unittest.TestCase):
    """Each test gets its own copy of one small repository with a branch that has every kind of change."""

    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.first = os.path.join(os.path.realpath(cls.temp.name), "first")
        self = cls()
        self.repo = cls.first
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Me")
        self.git("config", "user.email", "me@example.invalid")
        self.git("config", "maintenance.auto", "false")  # It runs in the background, and removes files while they are copied.
        self.put("app.txt", "".join(NUMBERS))
        self.put("old name.txt", "a\nb\nc\nd\ne\n")
        self.put("gone.txt", "bye\n")
        self.put("run.sh", "echo 1\n")
        self.save("base")
        self.git("checkout", "-qb", "feature")
        after = [*NUMBERS[:1], "new 2\n", *NUMBERS[2:20], "extra a\n", "extra b\n", *NUMBERS[20:30], *NUMBERS[31:39], "line 40, and no newline"]
        self.put("app.txt", "".join(after))
        self.git("mv", "old name.txt", "new ünï.txt")
        os.remove(os.path.join(self.repo, "gone.txt"))
        os.chmod(os.path.join(self.repo, "run.sh"), 0o755)
        self.put("logo.bin", b"\0\1\2")
        self.put("notes.md", "\none\n\n\n  two\n  two\n\nthree\nthree")
        self.save("work", "--author", "Ann <ann@example.invalid>")
        self.put("lib/a.txt", "a\r\n")
        self.save("more\n\nCo-authored-by: Bot <bot@example.invalid>", "--author", "Ann <ann@example.invalid>")

    def setUp(self):
        folder = tempfile.mkdtemp(dir=os.path.dirname(self.first))
        self.repo, self.out = os.path.join(folder, "app"), os.path.join(folder, "out")
        shutil.copytree(self.first, self.repo)

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, check=True, stdout=subprocess.PIPE).stdout.decode().strip()

    def put(self, path, content):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as handle:
            handle.write(content if isinstance(content, bytes) else content.encode())

    def save(self, message, *args):
        self.git("add", "-A")
        self.git("commit", "-qm", message, *args)

    def call(self, *argv):
        """-> (exit code, everything printed)"""
        out, before = io.StringIO(), os.getcwd()
        os.chdir(self.repo)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = tool.main(list(argv))
        finally:
            os.chdir(before)
        return code, out.getvalue()

    def plan(self, *parts, **more):
        path = os.path.join(self.out, "plan.json")
        with open(path) as handle:
            plan = json.load(handle)
        plan.update(parts=[{"title": f"Part {n}", "why": f"Reason {n}.", "files": files} for n, files in enumerate(parts, 1)], **more)
        with open(path, "w") as handle:
            json.dump(plan, handle)

    def start(self, target="main...feature"):
        code, text = self.call("start", target, "--out", self.out)
        self.assertEqual(code, 0, text)
        return text

    def show(self, part, path):
        return subprocess.run(["git", "show", f"feature-part-{part}:{path}"], cwd=self.repo, check=True, stdout=subprocess.PIPE).stdout.decode()

    GOOD = ([{"path": "app.txt", "hunks": [2]}, "new ünï.txt", "old name.txt"], ["lib/", "run.sh", {"path": "app.txt", "hunks": [1, 4]}, {"path": "notes.md", "hunks": [2]}], ["logo.bin", "gone.txt", {"path": "app.txt", "hunks": [3]}, {"path": "notes.md", "hunks": ["1-1", 3]}])

    def test_the_pieces_are_listed(self):
        text = self.start()
        for line in ("app.txt  +4 -3  changed, 4 hunks", "gone.txt  +0 -1  deleted, whole only", "logo.bin  +- --  new, whole only", "new ünï.txt  +5 -0  new, whole only, moved from old name.txt", "notes.md  +9 -0  new, 3 hunks", "run.sh  +0 -0  changed, whole only"):
            self.assertIn(line, text)
        with open(os.path.join(self.out, "pieces.diff")) as handle:
            pieces = handle.read()
        self.assertIn("=== app.txt hunk 2: line 21", pieces)
        self.assertIn("+extra a\n+extra b\n=== app.txt hunk 3", pieces)

    def test_parts_add_up_to_the_original_and_touch_nothing_else(self):
        self.put("app.txt", "my unsaved work\n")
        self.git("add", "app.txt")
        self.put("notes.txt", "mine")
        before = [self.git("status", "--porcelain"), self.git("rev-parse", "HEAD", "main", "feature"), self.git("diff", "--cached")]
        self.assertIn("uncommitted changes are not part of this", self.start())
        self.plan(*self.GOOD)
        code, text = self.call("make", self.out)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.git("rev-parse", "feature-part-3^{tree}"), self.git("rev-parse", "feature^{tree}"))
        self.assertEqual(self.git("rev-parse", "feature-part-1^", "feature-part-2^", "feature-part-3^"), self.git("rev-parse", "main", "feature-part-1", "feature-part-2"))
        self.assertEqual(self.show(1, "app.txt"), "".join([*NUMBERS[:20], "extra a\n", "extra b\n", *NUMBERS[20:]]))
        self.assertEqual(self.show(2, "app.txt"), "".join([*NUMBERS[:1], "new 2\n", *NUMBERS[2:20], "extra a\n", "extra b\n", *NUMBERS[20:39], "line 40, and no newline"]))
        self.assertEqual(self.show(2, "lib/a.txt"), "a\r\n")
        self.assertEqual(self.show(2, "notes.md"), "  two\n  two\n\n")
        self.assertEqual(self.git("ls-tree", "--name-only", "-z", "feature-part-1").split("\0")[:-1], ["app.txt", "gone.txt", "new ünï.txt", "run.sh"])
        self.assertTrue(self.git("ls-tree", "feature-part-2", "run.sh").startswith("100755"))
        self.assertEqual(before, [self.git("status", "--porcelain"), self.git("rev-parse", "HEAD", "main", "feature"), self.git("diff", "--cached")])
        self.assertEqual(self.call("check", self.out)[0], 0)

    def test_everyone_who_wrote_it_is_still_named(self):
        self.start()
        self.plan(*self.GOOD)
        self.call("make", self.out)
        self.assertEqual(self.git("log", "-1", "--format=%an %cn", "feature-part-2"), "Ann Me")
        self.assertNotIn("Tool", self.git("log", "-1", "--format=%B", "feature-part-2"))
        message = self.git("log", "-1", "--format=%B", "feature-part-2")
        self.assertEqual(message, "Part 2\n\nReason 2.\n\nPart 2 of 3, split from feature.\n\nCo-authored-by: Bot <bot@example.invalid>")
        with open(os.path.join(self.out, "part-2.md")) as handle:
            self.assertRegex(handle.read(), r"Reason 2\.\n\nPart 2 of 3, split from feature\. It builds on part 1[^]*?\n\n1\. Part 1\n2\. \*\*Part 2\*\*\n3\. Part 3\n".replace("[^]", r"[\s\S]"))

    def test_trailers_and_lines_can_be_chosen_in_the_plan(self):
        self.start()
        one, two, three = self.GOOD
        self.plan(one, two, three, by_line=["app.txt"], trailers=["Co-Authored-By: Tool <tool@example.invalid>", "Co-Authored-By: Bot <bot@example.invalid>"])
        self.assertIn("app.txt  +4 -3  changed, 5 hunks", self.start())
        self.plan([{"path": "app.txt", "hunks": 3}, *one[1:]], [*two[:2], {"path": "app.txt", "hunks": [1, 5]}, two[3]], [*three[:2], {"path": "app.txt", "hunks": ["2", 4]}, three[3]])
        code, text = self.call("make", self.out, "--dry-run")
        self.assertEqual(code, 0, text)
        self.assertIn("feature-part-1: Part 1\n  3 files changed, 6 insertions(+), 5 deletions(-)", text)
        self.assertEqual(self.git("branch", "--format=%(refname:short)"), "feature\nmain")
        self.assertEqual(self.call("make", self.out)[0], 0)
        self.assertEqual(self.show(1, "app.txt"), "".join([*NUMBERS[:20], "extra b\n", *NUMBERS[20:]]))
        self.assertEqual(self.git("log", "-1", "--format=%(trailers)", "feature-part-1").splitlines(), ["Co-Authored-By: Bot <bot@example.invalid>", "Co-Authored-By: Tool <tool@example.invalid>"])

    def test_a_plan_that_loses_or_repeats_a_piece_is_refused(self):
        self.start()
        one, two, three = self.GOOD
        for parts, words in (
            (([*one, "missing.txt"], two, three), "'missing.txt' is not a changed file"),
            ((one, two[1:], three), "lib/a.txt: not in any part"),
            ((one, two, ["logo.bin", "gone.txt"]), "app.txt hunks 3: not in any part"),
            ((one, two, ["logo.bin", "gone.txt"]), "notes.md hunks 1, 3: not in any part"),
            ((one, two, [*three, {"path": "app.txt", "hunks": "all"}]), "app.txt has hunks 1 to 4, not all"),
            ((one, two, [*three, {"path": "app.txt", "hunks": [2]}]), "app.txt hunk 2 is already in part 1"),
            ((one, two, [*three, "run.sh"]), "run.sh is already in part 2"),
            ((one, two, [*three, {"path": "app.txt", "hunks": [5]}]), "app.txt has hunks 1 to 4, not [5]"),
            ((one, two, [*three, {"path": "logo.bin", "hunks": [1]}]), "logo.bin can only be taken whole"),
            ((one, two, three, []), "part 4: is empty"),
            (([*one, *two, *three],), "at least two parts"),
        ):
            with self.subTest(words=words):
                self.plan(*parts)
                code, text = self.call("make", self.out)
                self.assertEqual(code, 1)
                self.assertIn(words, text)
        self.assertEqual(self.git("branch", "--format=%(refname:short)"), "feature\nmain")

    def test_a_new_plan_replaces_only_branches_it_made_itself(self):
        self.start()
        self.plan(*self.GOOD)
        self.call("make", self.out)
        one, two, three = self.GOOD
        self.plan(one, [*two, *three])
        self.assertEqual(self.call("make", self.out)[0], 0)
        self.assertEqual(self.git("branch", "--format=%(refname:short)"), "feature\nfeature-part-1\nfeature-part-2\nmain")
        self.git("checkout", "-q", "feature-part-1")
        self.assertIn("feature-part-1 is checked out", self.call("make", self.out)[1])
        self.put("mine.txt", "x")
        self.save("a fix after review")
        self.git("checkout", "-q", "feature")
        mine = self.git("rev-parse", "feature-part-1", "feature-part-2")
        code, text = self.call("make", self.out)
        self.assertEqual((code, mine), (1, self.git("rev-parse", "feature-part-1", "feature-part-2")))
        self.assertIn("feature-part-1 already exists and holds commits this did not make", text)
        code, text = self.call("check", self.out)
        self.assertEqual(code, 1)
        self.assertIn("feature-part-2: does not stand on the part before it", text)

    def test_every_part_is_tried_in_a_checkout_of_its_own(self):
        self.start()
        self.plan(*self.GOOD)
        self.call("make", self.out)
        script = "import os, sys; sys.exit(os.path.exists('lib/a.txt') and os.path.exists('gone.txt'))"
        code, text = self.call("check", self.out, "--run", f'"{sys.executable}" -c "{script}"')
        self.assertEqual(code, 1)
        self.assertRegex(text, r"equals the original exactly, as it was at commit [0-9a-f]{7}\npasses  before the change.*\npasses  feature-part-1.*\nFAILS \(1\)  feature-part-2.*\npasses  feature-part-3")
        # A part's own command replaces the common one, and nothing an earlier part left behind can help it.
        plan = os.path.join(self.out, "plan.json")
        with open(plan) as handle:
            text = json.load(handle)
        self.put(".git/info/exclude", "left.txt\n")
        for part in text["parts"][1:]:
            part["run"] = f'"{sys.executable}" -c "import os, sys; sys.exit(os.path.exists(\'left.txt\') or open(\'left.txt\', \'w\').close())"'
        with open(plan, "w") as handle:
            json.dump(text, handle)
        code, text = self.call("check", self.out)
        self.assertEqual(code, 0, text)
        self.assertRegex(text, r"not tried  before the change\nnot tried  feature-part-1\npasses  feature-part-2.*\npasses  feature-part-3")
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_other_peoples_changes_are_not_split_too(self):
        self.git("checkout", "-q", "main")
        self.put("theirs.txt", "x")
        self.save("someone else's")
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.git("checkout", "-q", "feature")
        self.git("merge", "-q", "--no-edit", "main")
        self.assertNotIn("theirs.txt", self.start())
        self.git("branch", "-f", "main", "main~1")
        code, text = self.call("start", "main...feature", "--out", self.out)
        self.assertEqual(code, 1)
        self.assertIn("Use origin/main...feature", text)
        self.assertNotIn("theirs.txt", self.start("origin/main...feature"))
        self.git("update-ref", "refs/remotes/origin/main", "main~0")
        self.git("branch", "-f", "main", "feature~1")
        self.start("main...feature")

    def test_start_again_keeps_the_plan_and_says_when_the_branch_moved(self):
        self.start()
        self.plan(*self.GOOD, name="smaller")
        self.put("app.txt", "all new\n")
        self.save("changed my mind")
        self.assertIn("feature has changed since this plan", self.call("make", self.out)[1])
        self.assertIn("hunk numbers may have moved", self.start())
        with open(os.path.join(self.out, "plan.json")) as handle:
            plan = json.load(handle)
        self.assertEqual((plan["name"], len(plan["parts"]), plan["head"]), ("smaller", 3, self.git("rev-parse", "feature")))

    def test_check_fails_when_newer_commits_are_in_no_part(self):
        self.start()
        self.plan(*self.GOOD)
        self.call("make", self.out)
        planned = self.git("rev-parse", "feature")
        self.put("late.txt", "x")
        self.save("a late fix")
        self.assertIn(f"equals feature at commit {planned[:7]} exactly", self.call("make", self.out)[1])
        for url in ("", "https://example.invalid/a/b/pull/1"):
            self.plan(*self.GOOD, url=url)
            code, text = self.call("check", self.out)
            self.assertEqual(code, 1, text)
            self.assertIn("feature has newer commits, and they are in no part", text)
        # The branch here can be behind. For a pull request, it can also be another one with the same name.
        self.git("branch", "other", "main")
        self.git("checkout", "-q", "other")
        self.put("other.txt", "x")
        self.save("not this pull request")
        for branch, url, expected in ((planned + "~1", "", 0), (planned + "~1", "https://example.invalid/a/b/pull/1", 0), ("other", "https://example.invalid/a/b/pull/1", 0), ("other", "", 1)):
            with self.subTest(branch=branch, url=url):
                self.plan(*self.GOOD, url=url)
                self.git("checkout", "-q", "-B", "feature", branch)
                code, text = self.call("check", self.out)
                self.assertEqual(code, expected, text)

    def test_the_head_is_a_branch_only_when_it_names_one(self):
        self.git("checkout", "-q", "--detach")  # So that HEAD is no help.
        self.git("update-ref", "refs/remotes/origin/HEAD", "feature")
        self.git("tag", "v1", "feature")
        sha, parent = self.git("rev-parse", "feature"), self.git("rev-parse", "feature~1")
        for n, (name, head_name, ref) in enumerate((
                ("feature", "feature", "refs/heads/feature"), ("heads/feature", "feature", "refs/heads/feature"), ("refs/heads/feature", "feature", "refs/heads/feature"),
                ("feature~1", parent, ""), ("feature^", parent, ""), ("feature@{0}", sha, ""), ("v1", sha, ""), ("HEAD", sha, ""), ("origin/HEAD", sha, ""), (sha[:9], sha, ""))):
            with self.subTest(name=name):
                out = self.out + str(n)
                code, text = self.call("start", f"refs/heads/main...{name}", "--out", out)
                self.assertEqual(code, 0, text)
                with open(os.path.join(out, "plan.json")) as handle:
                    plan = json.load(handle)
                self.assertEqual((plan["base_name"], plan["head_name"], plan["head_ref"]), ("main", head_name, ref))
        self.git("tag", "feature", "feature~1")
        self.assertIn("feature is both a branch and a tag here. For the branch, write refs/heads/feature", self.call("start", "main...feature", "--out", self.out)[1])

    def test_the_base_is_named_as_on_the_server(self):
        self.git("update-ref", "refs/remotes/upstream/release/1.2", "main")
        self.git("update-ref", "refs/remotes/upstream/main", "main")
        self.git("update-ref", "refs/remotes/origin/main", "feature~1")  # A fork's main can be ahead. Only a local main is compared with it.
        for n, (base, name) in enumerate((("upstream/main", "main"), ("upstream/release/1.2", "release/1.2"), ("origin/main", "main"), ("refs/remotes/upstream/main", "main"))):
            with self.subTest(base=base):
                code, text = self.call("start", f"{base}...feature", "--out", self.out + str(n))
                self.assertEqual(code, 0, text)
                with open(os.path.join(self.out + str(n), "plan.json")) as handle:
                    self.assertEqual(json.load(handle)["base_name"], name)
        self.assertIn("your local main is behind", self.call("start", "main...feature", "--out", self.out)[1])

    def test_a_branch_that_is_gone_is_mentioned(self):
        self.start()
        self.plan(*self.GOOD)
        self.assertNotIn("renamed or deleted", self.call("make", self.out)[1])
        self.git("branch", "-m", "feature", "renamed")
        code, text = self.call("check", self.out)
        self.assertEqual(code, 0, text)
        self.assertIn("the branch feature was renamed or deleted", text)

    def test_a_part_that_is_being_rebased_or_bisected_stays(self):
        self.start()
        self.plan(*self.GOOD)
        self.assertEqual(self.call("make", self.out)[0], 0)
        other = os.path.join(os.path.dirname(self.repo), "other")
        self.git("worktree", "add", "-q", other, "feature-part-2")
        before = self.git("rev-parse", "feature-part-2")
        rebase = ["git", "-C", other, "rebase", "-q", "--exec", "exit 1", "HEAD~1"]
        self.assertNotEqual(subprocess.run(rebase, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode, 0)
        for state in ("rebase", "bisect"):
            with self.subTest(state=state):
                self.assertNotIn("branch refs/heads/feature-part-2", self.git("worktree", "list", "--porcelain"))
                code, text = self.call("make", self.out)
                self.assertEqual(code, 1, text)
                self.assertIn("feature-part-2 is checked out or being rebased", text)
                self.assertEqual(self.git("rev-parse", "feature-part-2"), before)
            if state == "rebase":
                self.git("-C", other, "rebase", "--abort")
                self.git("-C", other, "bisect", "start", "HEAD", "main")

    def test_a_plan_with_a_wrong_type_is_refused(self):
        self.start()
        self.plan(*self.GOOD)
        self.assertEqual(self.call("make", self.out)[0], 0)
        path = os.path.join(self.out, "plan.json")
        with open(path) as handle:
            good = json.load(handle)
        first, *others = good["parts"]
        for change, words in (
                ({"parts": [{**first, "run": ["true", "exit 1"]}, *others]}, "`run` of part 1 must be one text"), ({"parts": [{**first, "run": 5}, *others]}, "`run` of part 1"),
                ({"trailers": "Co-Authored-By: X <x@example.invalid>"}, "`trailers` must be a list of texts"), ({"by_line": "app.txt"}, "`by_line` must be a list of texts"),
                ({"trailers": [1]}, "`trailers` must be"), ({"parts": 5}, "`parts` must be a list"), ({"name": None}, "is not a plan that start wrote")):
            with open(path, "w") as handle:
                json.dump({**good, **change}, handle)
            for command in (["start", "main...feature", "--out", self.out], ["make", self.out], ["check", self.out, "--run", "exit 0"]):
                with self.subTest(change=change, command=command[0]):
                    code, text = self.call(*command)
                    self.assertEqual(code, 1, text)
                    self.assertIn(words, text)
        with open(path, "w") as handle:
            json.dump({**good, "parts": [{**first, "files": [{"path": ["app.txt"]}, 7]}, *others]}, handle)
        self.assertIn("part 1: ['app.txt'] is not a changed file\n  part 1: 7 is not a changed file", self.call("make", self.out)[1])

    def test_a_plan_can_be_used_after_its_folder_is_gone(self):
        other, here = os.path.join(os.path.dirname(self.repo), "other"), self.repo
        self.git("worktree", "add", "-q", "--detach", other)
        self.repo = other
        self.start()
        self.plan(*self.GOOD)
        self.assertEqual(self.call("make", self.out)[0], 0)
        self.repo = here
        self.assertIn("holds the plan for feature in " + other, self.call("start", "main...feature", "--out", self.out)[1])
        self.git("worktree", "remove", other)
        code, text = self.call("check", self.out)
        self.assertEqual(code, 1)
        self.assertIn(f"{other} is not there any more. Run start again where the repository is now, with --out {self.out}", text)
        self.start()
        code, text = self.call("check", self.out)
        self.assertEqual(code, 0, text)

    def test_names_of_parts_are_safe_in_a_shell(self):
        for branch, name in (("fix$(id);x/ünï_1.2", "fix-id-x/ünï_1.2"), ("$", "split-" + self.git("rev-parse", "feature")[:7])):
            self.git("checkout", "-qb", branch, "feature")
            out = self.out + name.replace("/", "-")
            self.assertEqual(self.call("start", f"main...{branch}", "--out", out)[0], 0)
            with open(os.path.join(out, "plan.json")) as handle:
                self.assertEqual(json.load(handle)["name"], name)

    def test_branches_of_an_earlier_plan_go_or_stay_with_a_message(self):
        self.start()
        self.plan(*self.GOOD)
        self.call("make", self.out)
        self.git("checkout", "-q", "feature-part-1")
        self.put("mine.txt", "x")
        self.save("a fix after review")
        self.git("checkout", "-q", "feature")
        self.plan(*self.GOOD, name="smaller")
        code, text = self.call("make", self.out, "--dry-run")
        self.assertIn("feature-part-1: from an earlier plan. It stays, because it holds commits this did not make\nfeature-part-2: from an earlier plan. It would be deleted", text)
        self.assertNotIn("smaller", self.git("branch"))
        code, text = self.call("make", self.out)
        self.assertEqual(code, 0, text)
        self.assertIn("feature-part-3: from an earlier plan, now deleted", text)
        self.assertEqual(self.git("branch", "--format=%(refname:short)").splitlines(), ["feature", "feature-part-1", "main", "smaller-part-1", "smaller-part-2", "smaller-part-3"])
        self.assertEqual(self.git("log", "-1", "--format=%s", "feature-part-1"), "a fix after review")

    def test_the_dry_run_finds_branches_that_are_in_the_way(self):
        self.start()
        self.plan(*self.GOOD)
        self.git("branch", "feature-part-2", "main")
        code, text = self.call("make", self.out, "--dry-run")
        self.assertEqual(code, 1)
        self.assertIn("feature-part-2 already exists and holds commits this did not make", text)
        self.assertNotIn("the plan fits", text)
        self.git("branch", "-D", "feature-part-2")
        self.assertNotIn("replaced", self.call("make", self.out)[1])
        self.assertIn("feature-part-2: is there from the last time. It would be replaced", self.call("make", self.out, "--dry-run")[1])

    def test_check_asks_for_make_when_the_plan_has_changed(self):
        self.start()
        self.plan(*self.GOOD)
        self.call("make", self.out)
        self.plan(*self.GOOD, ["one more"])
        code, text = self.call("check", self.out)
        self.assertEqual(code, 1)
        self.assertIn("plan.json has changed since the branches were made: run make again", text)
        with open(os.path.join(self.out, "plan.json"), "r+") as handle:
            plan = json.load(handle)
            handle.seek(0)
            handle.truncate()
            json.dump({**plan, "parts": ["not a part"]}, handle)
        self.assertIn("run make again", self.call("check", self.out)[1])

    def test_a_file_that_becomes_a_folder_stays_in_one_part(self):
        self.git("checkout", "-qb", "folders", "main")
        os.remove(os.path.join(self.repo, "gone.txt"))
        self.put("gone.txt/in", "1\n")
        self.save("a folder now")
        self.start("main...folders")
        self.plan(["gone.txt/in"], ["gone.txt"])
        self.assertIn("part 1: gone.txt/in cannot be there before gone.txt is deleted, in part 2", self.call("make", self.out)[1])
        self.plan(["gone.txt"], [])
        self.assertIn("gone.txt/in: not in any part", self.call("make", self.out)[1])
        self.git("checkout", "-qb", "back")
        shutil.rmtree(os.path.join(self.repo, "gone.txt"))
        self.put("gone.txt", "a file again\n")
        self.put("n.txt", "1\n")
        self.save("a file again")
        self.assertEqual(self.call("start", "folders...back", "--out", self.out + "2")[0], 0)
        self.out += "2"
        self.plan(["gone.txt"], ["gone.txt/in", "n.txt"])
        self.assertIn("part 1: gone.txt cannot be there before gone.txt/in is deleted, in part 2", self.call("make", self.out)[1])
        for parts in ((["gone.txt/in"], ["gone.txt", "n.txt"]), (["gone.txt", "gone.txt/in"], ["n.txt"])):
            self.plan(*parts)
            code, text = self.call("make", self.out)
            self.assertEqual(code, 0, text)

    @unittest.skipUnless(shutil.which("ssh-keygen"), "needs ssh-keygen to sign a commit")
    def test_signatures_in_the_log_do_not_matter(self):
        key = os.path.join(os.path.dirname(self.repo), "key")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
        with open(key + ".pub") as public, open(key + ".allowed", "w") as handle:
            handle.write("me@example.invalid " + public.read())
        for name, value in (("gpg.format", "ssh"), ("user.signingkey", key + ".pub"), ("gpg.ssh.allowedSignersFile", key + ".allowed"), ("log.showSignature", "true")):
            self.git("config", name, value)
        self.git("commit", "-q", "-S", "--amend", "--no-edit")
        self.start()
        self.plan(*self.GOOD)
        code, text = self.call("make", self.out)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.git("log", "--no-show-signature", "-1", "--format=%an|%(trailers)", "feature-part-1").strip(), "Ann|Co-authored-by: Bot <bot@example.invalid>")

    def test_a_folder_given_from_a_subfolder(self):
        os.chdir(os.path.join(self.repo, "lib"))
        self.addCleanup(os.chdir, ROOT)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tool.main(["start", "main...feature", "--out", "../../plan"]), 0)
        self.assertTrue(os.path.exists(os.path.join(os.path.dirname(self.repo), "plan", "plan.json")))

    def test_the_list_says_what_the_plan_needs_to_know(self):
        self.git("checkout", "-qb", "list", "main")
        self.git("mv", "old name.txt", "README.md")
        self.save("a name with R")
        self.git("mv", "README.md", "Read me.md")
        self.git("mv", "run.sh", "Run.txt")
        self.put("app.txt", "".join([*NUMBERS[1:9], "new 10\n", "added\n", *NUMBERS[10:39], "line 40"]))
        self.save("more")
        self.start("list~1...list")
        self.plan(by_line=["app.txt", "nope.txt"])
        text = self.start("list~1...list")
        for line in ("Read me.md  +5 -0  new, whole only, moved from README.md", "Run.txt  +1 -0  new, whole only, moved from run.sh",
                     "note: by_line has 'nope.txt', which is not a changed file", "note: by_line divides nothing in app.txt"):
            self.assertIn(line, text)
        with open(os.path.join(self.out, "pieces.diff")) as handle:
            pieces = handle.read()
        self.assertIn("=== app.txt hunk 1: line 1  \n-line 1\n=== app.txt hunk 2: line 9", pieces)
        self.assertIn("-line 40\n+line 40\n\\ No newline at end of file\n", pieces)

    def test_a_range_is_compared_with_the_branch_it_named(self):
        self.git("update-ref", "refs/remotes/origin/feature", "feature")
        self.git("commit", "-q", "--amend", "-m", "before a rebase")
        self.start("main...origin/feature")
        self.plan(*self.GOOD)
        self.call("make", self.out)
        code, text = self.call("check", self.out)
        self.assertEqual(code, 0, text)
        self.assertNotIn("has changed", text)
        self.put("late.txt", "x")
        self.save("a late fix")
        self.git("update-ref", "refs/remotes/origin/feature", "feature")
        self.assertIn("feature has newer commits", self.call("check", self.out)[1])

    def test_a_link_to_any_tab_of_a_pull_request(self):
        """With a stand-in for gh, and this repository in place of the one on GitHub."""
        bin_folder = os.path.join(os.path.dirname(self.repo), "bin")
        os.makedirs(bin_folder)
        pr = {"url": "https://example.invalid/a/b/pull/7", "baseRefName": "main", "headRefName": "feature", "headRefOid": self.git("rev-parse", "feature")}
        with open(os.path.join(bin_folder, "gh"), "w") as handle:
            handle.write(f"#!/bin/sh\n[ \"$3\" = {pr['url']} ] || [ \"$3\" = 7 ] || exit 1\ncat <<'END'\n{json.dumps(pr)}\nEND\n")
        os.chmod(os.path.join(bin_folder, "gh"), 0o755)
        self.git("update-ref", "refs/pull/7/head", "feature")
        self.git("config", f"url.file://{self.repo}.insteadOf", "https://example.invalid/a/b.git")
        before = os.environ["PATH"]
        self.addCleanup(os.environ.__setitem__, "PATH", before)
        os.environ["PATH"] = bin_folder + os.pathsep + before
        for target in ("7", "#7", *(pr["url"] + end for end in ("", "/", "/files", "/files/1234567..89abcde", "#discussion_r1", "?w=1"))):
            with self.subTest(target=target):
                self.assertIn("main...feature: 8 files, 2 commits", self.start(target))
        self.assertIn("give a PR URL", self.call("start", pr["url"] + "x")[1])

    def test_two_branches_never_share_a_plan(self):
        self.start("main...HEAD")
        self.plan(*self.GOOD)
        self.assertEqual(self.call("make", self.out)[0], 0)
        made = self.git("branch", "--format=%(refname:short) %(objectname)")
        self.assertIn("feature-part-3", made)
        self.git("checkout", "-qb", "other")
        self.put("other.txt", "x")
        self.save("other work")
        code, text = self.call("start", "main...HEAD", "--out", self.out)
        self.assertEqual(code, 1)
        self.assertIn("holds the plan for feature in " + self.repo, text)
        self.git("checkout", "-q", "--detach")
        self.assertEqual(self.call("start", "main...HEAD", "--out", self.out + "2")[0], 0)
        with open(os.path.join(self.out + "2", "plan.json")) as handle:
            self.assertEqual(json.load(handle)["name"], "split-" + self.git("rev-parse", "other")[:7])
        self.assertEqual(self.call("start", "main...HEAD~1", "--out", self.out + "3")[0], 0)
        code, text = self.call("start", "main...HEAD~2", "--out", self.out + "3")
        self.assertIn("holds the plan for " + self.git("rev-parse", "other~1"), text)
        self.git("branch", "-D", "other")
        self.assertEqual(self.git("for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads"), made)

    def test_check_leaves_other_worktrees_alone(self):
        self.start()
        self.plan(*self.GOOD)
        self.call("make", self.out)
        disk = os.path.join(os.path.dirname(self.repo), "disk")
        self.git("worktree", "add", "-q", "-b", "mine", os.path.join(disk, "mine"))
        self.git("worktree", "add", "-q", "--detach", os.path.join(self.out, "worktree"))  # Left by a check that was killed.
        shutil.rmtree(os.path.join(self.out, "worktree"))
        os.rename(disk, disk + " unplugged")
        code, text = self.call("check", self.out, "--run", "exit 0")
        self.assertEqual(code, 0, text)
        os.rename(disk + " unplugged", disk)
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 2)
        self.assertEqual(self.git("-C", os.path.join(disk, "mine"), "branch", "--show-current"), "mine")

    def test_bad_input_is_a_plain_error(self):
        for argv, words in ((("start", "nope"), "give a PR URL"), (("start", "main...nope"), "no commit called 'nope'"), (("start", "main...main"), "no change to split"), (("make", self.repo), "run start first")):
            code, text = self.call(*argv)
            self.assertEqual(code, 1)
            self.assertIn(words, text)
        self.assertIn("has other files in it", self.call("start", "main...feature", "--out", self.repo)[1])
        self.assertIn("split_pr: ", self.call("start", "main...feature", "--out", os.path.join(self.repo, "app.txt"))[1])


if __name__ == "__main__":
    unittest.main()

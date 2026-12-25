#!/usr/bin/env python3
"""Turn one large branch into a stack of small ones, without writing a line of new code.

  split_pr.py start <PR url | N | base...head>   list the pieces of the change, and begin plan.json
  split_pr.py make  <folder> [--dry-run]         create one branch per part of plan.json
  split_pr.py check <folder> [--run "npm test"]  prove nothing was lost, and test every part

Every line comes from the original branch, so the last part must equal it exactly. The original branch, the
files you have open and the index are never touched, and nothing is pushed.
"""

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter

MARKER = ".pr-slices"
REGULAR = ("100644", "100755")
HUNK = re.compile(rb"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$", re.MULTILINE)
SAME_NUMBERS = ["--no-renames", "--no-ext-diff", "--no-textconv", "--no-color", "--diff-algorithm=histogram"]


class Problem(Exception):
    """Something the person or agent can act on. Printed without a traceback."""


def run(args, stdin=None, env=None, cwd=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GH_PROMPT_DISABLED="1", **(env or {}))
    try:
        done = subprocess.run(args, check=False, input=stdin, capture_output=True, env=env, cwd=cwd)
    except FileNotFoundError:
        raise Problem(f"`{args[0]}` is not installed or not on PATH")
    if done.returncode:
        raise Problem(f"`{' '.join(args[:3])} …` failed: {done.stderr.decode('utf-8', 'replace').strip()}")
    return done.stdout


def git(*args, **options):
    return os.fsdecode(run(["git", *args], **options)).strip()


def find(revision):
    """The commit a name stands for, or None."""
    try:
        return git("rev-parse", "--verify", "--quiet", "--end-of-options", revision + "^{commit}")
    except Problem:
        return None


def commit(revision):
    sha = find(revision)
    if not sha:
        raise Problem(f"there is no commit called {revision!r} here")
    return sha


def read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return None
    except ValueError as error:
        raise Problem(f"{path} is not valid JSON: {error}")


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def read_plan(folder):
    """The plan, or None. People and agents write in it, so a wrong type gets a message here. `assign` checks what the parts hold."""
    path = os.path.join(folder, "plan.json")
    plan = read_json(path)
    if plan is None:
        return None
    if not isinstance(plan, dict) or not all(isinstance(plan.get(key), str) for key in ("repo", "base", "head", "base_name", "head_name", "url", "name")):
        raise Problem(f"{path} is not a plan that start wrote, or a line of it is missing. Move it away and run start again")
    for key in ("by_line", "trailers"):
        if not isinstance(plan.get(key) or [], list) or not all(isinstance(one, str) for one in plan.get(key) or []):
            raise Problem(f'{path}: `{key}` must be a list of texts, such as ["..."]')
    if not isinstance(plan.get("parts"), list):
        raise Problem(f"{path}: `parts` must be a list")
    for n, part in enumerate(plan["parts"], 1):
        if isinstance(part, dict) and not isinstance(part.get("run", ""), str):
            raise Problem(f'{path}: `run` of part {n} must be one text, such as "npm ci && npm test"')
    return plan


# ---------- the change, cut into pieces ----------

def read_change(base, head, by_line=()):
    """-> {path: {status, modes, blobs, added, deleted, hunks}}. A file with no hunks can only be taken whole."""
    files, raw = {}, run(["git", "diff-tree", "-r", "-z", "--raw", "--full-index", "--no-renames", base, head]).split(b"\0")
    for meta, path in zip(raw[0::2], raw[1::2]):
        old_mode, mode, old_blob, blob, status = meta.decode().lstrip(":").split(" ")
        files[os.fsdecode(path)] = {"status": status, "old_mode": old_mode, "mode": mode, "old_blob": old_blob, "blob": blob, "hunks": []}
    for line in run(["git", "diff-tree", "-r", "-z", "--numstat", "--no-renames", base, head]).split(b"\0")[:-1]:
        added, deleted, path = line.split(b"\t", 2)
        files[os.fsdecode(path)].update(added=added.decode(), deleted=deleted.decode())
    # One section for each new or modified file, in the same order as above.
    patch = run(["git", "diff-tree", "-r", "-p", "-U0", "--inter-hunk-context=0", "--diff-filter=AM", *SAME_NUMBERS, base, head])
    sections = re.split(rb"^diff --git .*\n", patch, flags=re.MULTILINE)[1:]
    written = [item for item in files.values() if item["status"] in "AM"]
    for item, section in zip(written, sections):
        if item["mode"] in REGULAR and (item["status"] == "A" or item["old_mode"] in REGULAR):
            for match in HUNK.finditer(section):
                a, b, c, d = (1 if number is None else int(number) for number in match.groups()[:4])
                item["hunks"].append({"old": a if b == 0 else a - 1, "gone": b, "new": c - 1, "come": d, "where": match.group(5).decode("utf-8", "replace")})
    text = [item for item in written if item["hunks"]]
    data = read_blobs([item[key] for item in text for key in ("old_blob", "blob") if item[key].strip("0")])
    for item in text:
        cut = every_line if any(item is files.get(path) for path in by_line) else at_blank_lines
        item["old_lines"], item["lines"] = (re.findall(rb"[^\n]*\n|[^\n]+$", data.get(item[key], b"")) for key in ("old_blob", "blob"))
        item["hunks"] = [block for hunk in item["hunks"] for block in (cut(hunk, item["lines"]) if not hunk["gone"] else [hunk])]
        if len(item["hunks"]) < 2 or assemble(item, range(1, len(item["hunks"]) + 1)) != data[item["blob"]]:
            item["hunks"] = []
    return files


def at_blank_lines(hunk, new):
    """Added text, such as a new file, can be divided where it has blank lines. They stay with the block above."""
    blocks, first, end = [], hunk["new"], hunk["new"] + hunk["come"]
    for n in range(first + 1, end + 1):
        if n == end or (new[n].strip() and not new[n - 1].strip() and any(line.strip() for line in new[first:n])):
            blocks.append({**hunk, "new": first, "come": n - first})
            first = n
    return blocks


def every_line(hunk, _new):
    return [{**hunk, "new": n, "come": 1} for n in range(hunk["new"], hunk["new"] + hunk["come"])]


def read_blobs(shas):
    """Read through one process, because starting git for each file is slow in a large change."""
    out, at, data = run(["git", "cat-file", "--batch"], stdin="".join(sha + "\n" for sha in shas).encode()), 0, {}
    for sha in shas:
        end = out.index(b"\n", at)
        size = int(out[at:end].split(b" ")[2])
        data[sha], at = out[end + 1:end + 1 + size], end + size + 2
    return data


def assemble(item, chosen):
    """The old file with only the chosen hunks applied."""
    old, new, out, at = item["old_lines"], item["lines"], [], 0
    for number, hunk in enumerate(item["hunks"], 1):
        if number in chosen:
            out += old[at:hunk["old"]] + new[hunk["new"]:hunk["new"] + hunk["come"]]
            at = hunk["old"] + hunk["gone"]
    return b"".join(out + old[at:])


# ---------- start ----------

def branch_of(name):
    """The full name of the branch that a name stands for, such as refs/heads/login, or "" for a tag, a commit or login~1."""
    if find("refs/heads/" + name) and find("refs/tags/" + name):
        raise Problem(f"{name} is both a branch and a tag here. For the branch, write refs/heads/{name}")
    full = git("rev-parse", "--symbolic-full-name", name)
    return full if re.match(r"refs/(heads|remotes)/", full) and not full.endswith("/HEAD") else ""


def find_change(target, base_name=None):
    """-> base and head commits, their names, and a link to the pull request if it is one"""
    link = re.match(r"https?://[^/]+/[^/]+/[^/]+/pull/\d+(?=$|[/?#])", target)  # What follows is only a tab or a place on the page.
    match = not link and re.fullmatch(r"([^\s-][^\s]*?)\.{2,3}([^\s.-][^\s]*)", target)
    if match:
        base_name, head_name = match.groups()
        base, head, url = commit(base_name), commit(head_name), ""
        base_ref, head_ref = branch_of(base_name), branch_of(head_name)
        base_name = re.sub(r"^refs/(heads|remotes/[^/]+)/", "", base_ref or base_name)  # As the server calls it: a pull request is opened against it.
        # Without a branch it is HEAD~1 or a commit. Two branches could share such a name, so use the commit.
        head_name = re.sub(r"^refs/(heads|remotes)/", "", head_ref or head)
        remote = not base_ref.startswith("refs/remotes/") and find(f"refs/remotes/origin/{base_name}")
        ours, theirs = git("merge-base", base, head), remote and git("merge-base", remote, head)
        if remote and ours != theirs and git("merge-base", ours, theirs) == ours:
            raise Problem(f"your local {base_name} is behind the one this branch started from, so other people's changes would be split too. "
                          f"Use origin/{base_name}...{head_name}")
    elif link or re.fullmatch(r"#?\d+", target):
        pr = json.loads(run(["gh", "pr", "view", link.group(0) if link else target.strip("#"), "--json", "url,baseRefName,headRefName,headRefOid"]))
        host, repo, number = re.match(r"https?://([^/]+)/([^/]+/[^/]+)/pull/(\d+)", pr["url"]).groups()
        run(["git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential", "fetch", "-q", "--no-tags",
             f"https://{host}/{repo}.git", f"refs/heads/{pr['baseRefName']}", f"refs/pull/{number}/head"])
        with open(git("rev-parse", "--git-path", "FETCH_HEAD"), encoding="utf-8") as handle:
            base = handle.readline().split()[0]
        head, base_name, head_name, url = pr["headRefOid"], pr["baseRefName"], pr["headRefName"], pr["url"]
        head_ref = "refs/heads/" + head_name
    else:
        raise Problem(f"cannot read {target!r}: give a PR URL, a PR number, or base...head")
    return {"base": git("merge-base", base, head), "head": commit(head), "base_name": base_name,
            "head_name": re.sub(r"^origin/", "", head_name), "head_ref": head_ref, "url": url}


def start(args):
    out = args.out and os.path.abspath(args.out)
    os.chdir(git("rev-parse", "--show-toplevel"))
    plan = find_change(args.target)
    if git("status", "--porcelain"):
        print("note: uncommitted changes are not part of this")
    name = f"split-{plan['head'][:7]}" if commit(plan["head"]).startswith(plan["head_name"]) else plan["head_name"]
    # Somebody else may have chosen the branch's name, and the names of the parts end up in shell commands.
    name = re.sub(r"[^\w./-]+", "-", name).strip("-") or f"split-{plan['head'][:7]}"
    folder = out or os.path.join(os.path.expanduser("~"), ".cache", "pr-slices", "split-" + re.sub(r"[^\w.-]+", "-", f"{os.path.basename(os.getcwd())}-{name}"))
    if os.path.isdir(folder) and os.listdir(folder) and not os.path.exists(os.path.join(folder, MARKER)):
        raise Problem(f"{folder} has other files in it; give --out an empty or new folder")
    before = read_plan(folder) or {}
    moved_here = before and not os.path.isdir(before["repo"])  # The clone was moved, or start ran in a worktree that is gone.
    if before and (before["repo"] != os.getcwd() and not moved_here or before["head_name"] != plan["head_name"] or before["url"] and plan["url"] and before["url"] != plan["url"]):
        raise Problem(f"{folder} holds the plan for {before['url'] or before['head_name']} in {before['repo']}. Give --out another folder")
    files = read_change(plan["base"], plan["head"], before.get("by_line") or [])
    if not files:
        raise Problem("there is no change to split. If this is a pull request, it may be merged already")
    os.makedirs(folder, exist_ok=True)
    open(os.path.join(folder, MARKER), "w").close()
    for path in before.get("by_line") or []:
        if path not in files:
            print(f"note: by_line has {path!r}, which is not a changed file")
        elif all(hunk["gone"] for hunk in files[path]["hunks"]):
            print(f"note: by_line divides nothing in {path}, because its added lines replace others or it can only be taken whole")
    if before.get("parts") and before["head"] != plan["head"]:
        print("note: the branch has changed since the plan was made. Its parts are kept, but hunk numbers may have moved: check them")
    write_json(os.path.join(folder, "plan.json"), {**plan, "repo": os.getcwd(), "name": before.get("name") or name,
                                                     "by_line": before.get("by_line") or [], "trailers": before.get("trailers") or [], "parts": before.get("parts") or []})
    with open(os.path.join(folder, "pieces.diff"), "wb") as handle:
        for path, item in files.items():
            for number, hunk in enumerate(item["hunks"], 1):
                title = os.fsencode(f"=== {path} hunk {number}: line {hunk['new'] + (1 if hunk['come'] else 2)}  ") + hunk["where"].encode()
                gone, come = item["old_lines"][hunk["old"]:hunk["old"] + hunk["gone"]], item["lines"][hunk["new"]:hunk["new"] + hunk["come"]]
                handle.writelines([title, b"\n", *(sign + line + (b"" if line.endswith(b"\n") else b"\n\\ No newline at end of file\n") for sign, some in ((b"-", gone), (b"+", come)) for line in some)])
    renames = git("diff-tree", "-r", "-M", "--diff-filter=R", "--name-status", "-z", plan["base"], plan["head"]).split("\0")
    moved = dict(zip(renames[2::3], renames[1::3]))  # Three fields each: R100, the old path, the new one.
    print(f"{plan['base_name']}...{plan['head_name']}: {len(files)} files, {git('rev-list', '--count', plan['base'] + '..' + plan['head'])} commits")
    for path, item in files.items():
        kind = {"A": "new", "D": "deleted", "M": "changed", "T": "type changed"}[item["status"]]
        print(f"  {path}  +{item['added']} -{item['deleted']}  {kind}" + (f", {len(item['hunks'])} hunks" if item["hunks"] else ", whole only")
              + (f", moved from {moved[path]}" if path in moved else ""))
    print(f"\nthe whole change: git diff {plan['base'][:12]} {plan['head'][:12]}\nhunks, numbered: {os.path.join(folder, 'pieces.diff')}\nwrite the parts in: {os.path.join(folder, 'plan.json')}")


# ---------- make ----------

def numbers(wanted):
    """[1, "3-5"] -> [1, 3, 4, 5], or None if it cannot be read"""
    out = []
    for one in wanted if isinstance(wanted, list) else [wanted]:
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", str(one))
        if not match:
            return None
        out += range(int(match.group(1)), int(match.group(2) or match.group(1)) + 1)
    return out


def assign(plan, files):
    """-> for each part, {path: hunk numbers, or None for the whole file}. Every piece belongs to exactly one part."""
    errors, owner, taken = [], {}, []
    if len(plan["parts"]) < 2:
        raise Problem("plan.json needs at least two parts")
    for n, part in enumerate(plan["parts"], 1):
        mine = {}
        taken.append(mine)
        if not isinstance(part, dict) or not all(isinstance(part.get(key), str) and part[key].strip() for key in ("title", "why")) or not isinstance(part.get("files"), list):
            errors.append(f"part {n}: needs a title, a why and a list of files")
            continue
        for entry in part["files"]:
            path, wanted = (entry.get("path"), entry.get("hunks")) if isinstance(entry, dict) else (entry, None)
            inside = [one for one in files if isinstance(path, str) and path.endswith("/") and one.startswith(path)]
            if not inside and (not isinstance(path, str) or path not in files):
                errors.append(f"part {n}: {path!r} is not a changed file")
                continue
            for one in inside or [path]:
                every = list(range(1, len(files[one]["hunks"]) + 1))
                chosen = every if wanted is None else numbers(wanted)
                if wanted is not None and (not chosen or any(number not in every for number in chosen)):
                    errors.append(f"part {n}: {one} " + (f"has hunks 1 to {len(every)}, not {wanted}" if every else "can only be taken whole"))
                    continue
                for number in chosen or [0]:
                    if (one, number) in owner:
                        errors.append(f"part {n}: {one}{f' hunk {number}' if number else ''} is already in part {owner[one, number]}")
                    owner[one, number] = n
                    mine.setdefault(one, set()).add(number)
        if not mine:
            errors.append(f"part {n}: is empty")
    for path, item in files.items():
        left = [number for number in range(1, len(item["hunks"]) + 1) or [0] if (path, number) not in owner]
        if left:
            errors.append(f"{path}{' hunks ' + ', '.join(map(str, left)) if left != [0] else ''}: not in any part")
    # Where a file becomes a folder, or the other way round, git drops the old one as soon as the new one is added.
    first = {}
    for (path, _), n in owner.items():
        first[path] = min(n, first.get(path, n))
    for path in files:
        for end in (at for at, letter in enumerate(path) if letter == "/" and path[:at] in files):
            gone, new = sorted((path, path[:end]), key=lambda one: files[one]["status"] != "D")
            if files[gone]["status"] == "D" and new in first and first[new] < first.get(gone, 0):
                errors.append(f"part {first[new]}: {new} cannot be there before {gone} is deleted, in part {first[gone]}. Put both in one part")
    if errors:
        raise Problem("the plan does not fit the change:\n  " + "\n  ".join(errors))
    return taken


def credits(base, head):
    """The main author, and everyone else who must stay named: other authors and existing co-authors."""
    authors = Counter(git("log", "--no-show-signature", "--no-merges", "--format=%an <%ae>", f"{base}..{head}").splitlines())
    helpers = git("log", "--no-show-signature", "--format=%(trailers:key=Co-authored-by,valueonly,unfold)", f"{base}..{head}").splitlines()
    main = authors.most_common(1)[0][0] if authors else git("log", "--no-show-signature", "-1", "--format=%an <%ae>", head)
    return main, [one for one in dict.fromkeys([*authors, *filter(None, helpers)]) if one != main]


def build_trees(plan, files, taken, index):
    """Yields the tree after each part."""
    env, nothing, have = {"GIT_INDEX_FILE": index}, "0" * len(plan["base"]), {}
    git("read-tree", plan["base"], env=env)
    for part in taken:
        remove, add = [], []
        for path, chosen in part.items():
            item = files[path]
            have.setdefault(path, set()).update(chosen)
            if item["status"] == "D":
                remove.append(f"0 {nothing}\t{path}")
                continue
            sha = item["blob"]
            if len(have[path]) < len(item["hunks"]):
                sha = git("hash-object", "-w", "--stdin", stdin=assemble(item, have[path]))
            add.append(f"{item['mode']} {sha}\t{path}")
        git("update-index", "-z", "--index-info", env=env, stdin=os.fsencode("".join(entry + "\0" for entry in remove + add)))
        yield git("write-tree", env=env)


def branches_in_use():
    """Checked out in any worktree, or in the middle of a rebase or bisect there: git then lists the worktree without its branch."""
    used = {line[len("branch refs/heads/"):] for line in git("worktree", "list", "--porcelain").splitlines() if line.startswith("branch ")}
    shared = git("rev-parse", "--git-common-dir")
    for place in [shared, *glob.glob(os.path.join(glob.escape(shared), "worktrees", "*"))]:
        for name in ("rebase-merge/head-name", "rebase-merge/update-refs", "rebase-apply/head-name", "BISECT_START"):
            try:
                with open(os.path.join(place, name), "rb") as handle:
                    used.update(re.sub(r"^refs/heads/", "", line) for line in os.fsdecode(handle.read()).splitlines())
            except FileNotFoundError:
                pass
    return used


def load(folder):
    plan = read_plan(folder)
    if not plan:
        raise Problem(f"{folder} has no plan.json: run start first")
    if not os.path.isdir(plan["repo"]):
        raise Problem(f"{plan['repo']} is not there any more. Run start again where the repository is now, with --out {folder}")
    os.chdir(plan["repo"])
    if plan.get("head_ref") and not plan["url"] and not find(plan["head_ref"]):
        print(f"note: the branch {plan['head_name']} was renamed or deleted, so commits added to it since this plan cannot be noticed")
    if has_newer_commits(plan):
        print(f"note: {plan['head_name']} has changed since this plan. Run start again to include that")
    return plan


def has_newer_commits(plan):
    """Whether the original branch went on after the plan was made. It may also only be behind. For a pull request, the
    branch of that name here may be another one (a fork's main), so there it has to contain the planned commit."""
    now, head = find(plan.get("head_ref", "")), plan["head"]
    return bool(now) and git("rev-list", "--count", f"{head}..{now}") != "0" and (not plan["url"] or git("rev-list", "--count", f"{now}..{head}") == "0")


def made_from(plan):
    """What the branches depend on. A part's command is not in it, so it can be changed without making them again."""
    return [plan["head"], plan["name"], plan.get("by_line"), plan.get("trailers"),
            [{key: part[key] for key in part if key != "run"} if isinstance(part, dict) else part for part in plan["parts"]]]


def make(args):
    folder = os.path.abspath(args.folder)
    plan = load(folder)
    files = read_change(plan["base"], plan["head"], plan.get("by_line") or [])
    taken, total = assign(plan, files), len(plan["parts"])
    index = os.path.join(folder, "index")
    try:
        trees = list(build_trees(plan, files, taken, index))
    finally:
        if os.path.exists(index):
            os.remove(index)
    if trees[-1] != git("rev-parse", plan["head"] + "^{tree}"):
        raise Problem("the last part does not equal the original, so no branch was made. This is a fault in this script")
    names = [f"{plan['name']}-part-{n}" for n in range(1, total + 1)]
    git("check-ref-format", "--branch", names[0])
    for name, part, below, tree in zip(names, plan["parts"], [plan["base"], *trees], trees):
        print(f"{name}: {part['title'].strip()}\n  {git('diff', '--shortstat', '--no-renames', below, tree)}")
    made, busy, updates = (read_json(os.path.join(folder, "made.json")) or {}).get("branches", {}), branches_in_use(), []
    left_over = {name: sha for name, sha in made.items() if name not in names and find("refs/heads/" + name)}  # From a plan with more parts, or another name.
    for name, sha in list(left_over.items()):
        if find("refs/heads/" + name) != sha:
            print(f"{name}: from an earlier plan. It stays, because it holds commits this did not make")
            del left_over[name]
        elif args.dry_run:
            print(f"{name}: from an earlier plan. It would be deleted")
    for name in [*names, *left_over]:
        now = find("refs/heads/" + name)
        if now and now != made.get(name):
            raise Problem(f"the branch {name} already exists and holds commits this did not make. Change `name` in plan.json, or remove the branch yourself")
        if now and name in busy:
            raise Problem(f"the branch {name} is checked out or being rebased, here or in another worktree: finish that or switch to another branch first")
        if now and name in names and args.dry_run:
            print(f"{name}: is there from the last time. It would be replaced")
    if args.dry_run:
        print("the plan fits: these parts add up to the original. No branch was made")
        return

    author, others = credits(plan["base"], plan["head"])
    who = dict(zip(("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL"), re.fullmatch(r"(.*) <(.*)>", author).groups()))
    sign = ["-S"] if git("config", "--type=bool", "--default=false", "--get", "commit.gpgsign") == "true" else []
    parent, new, source = plan["base"], {}, plan["url"] or plan["head_name"]
    trailers = {line.lower(): line for line in [*(f"Co-authored-by: {one}" for one in others), *(plan.get("trailers") or [])]}
    for n, (part, tree) in enumerate(zip(plan["parts"], trees), 1):
        message = f"{part['title'].strip()}\n\n{part['why'].strip()}\n\nPart {n} of {total}, split from {source}.\n\n" + "\n".join(trailers.values())
        parent = new[names[n - 1]] = git("commit-tree", *sign, tree, "-p", parent, stdin=message.strip().encode() + b"\n", env=who)
    nothing = "0" * len(plan["base"])
    updates += [f"update refs/heads/{name} {new[name]} {find('refs/heads/' + name) or nothing}" for name in names]
    updates += [f"delete refs/heads/{name} {sha}" for name, sha in left_over.items()]
    git("update-ref", "--stdin", stdin=("\n".join(updates) + "\n").encode())
    for name in left_over:
        print(f"{name}: from an earlier plan, now deleted")
    write_json(os.path.join(folder, "made.json"), {"branches": new, "from": made_from(plan)})

    for n in range(1, total + 1):
        with open(os.path.join(folder, f"part-{n}.md"), "w", encoding="utf-8") as handle:
            after = f" It builds on part {n - 1}, so review only what this one changes." if n > 1 else ""
            handle.write(f"{plan['parts'][n - 1]['why'].strip()}\n\nPart {n} of {total}, split from {source}.{after} "
                         "Together the parts equal the original exactly.\n\n" + "".join(
                             f"{i}. {'**' if i == n else ''}{one['title'].strip()}{'**' if i == n else ''}\n" for i, one in enumerate(plan["parts"], 1)))
    print(f"the last part equals {plan['head_name']} at commit {plan['head'][:7]} exactly. Nothing was pushed. Descriptions for the pull requests: {os.path.join(folder, 'part-N.md')}")


# ---------- check ----------

def check(args):
    folder = os.path.abspath(args.folder)
    plan = load(folder)
    made = read_json(os.path.join(folder, "made.json"))
    if not made:
        raise Problem("there are no branches yet: run make first")
    if made.get("from") != made_from(plan):
        raise Problem("plan.json has changed since the branches were made: run make again")
    made = made["branches"]
    bad, below = False, plan["base"]
    for name in made:
        now = commit("refs/heads/" + name)
        if git("merge-base", below, now) != below:
            print(f"{name}: does not stand on the part before it")
            bad = True
        below = now
    different = git("diff", "--name-only", "--no-renames", below, plan["head"]).splitlines()
    print(f"the last part {'differs from the original in: ' + ', '.join(different) if different else 'equals the original exactly'}, as it was at commit {plan['head'][:7]}")
    bad = bad or bool(different)
    if has_newer_commits(plan):
        print(f"FAILS: {plan['head_name']} has newer commits, and they are in no part. Run start and make again")
        bad = True
    # A part can have a command of its own, because the tests of later parts are not there yet.
    tries = [("before the change", plan["base"], args.run), *((name, "refs/heads/" + name, part.get("run") or args.run) for name, part in zip(made, plan["parts"]))]
    if any(command for _, _, command in tries):
        bad = try_out(folder, plan, tries) or bad
    return 1 if bad else 0


def try_out(folder, plan, tries):
    """Run each command in a checkout as clean as a fresh clone, so that nothing left by one part helps the next."""
    place, failed = os.path.join(folder, "worktree"), []
    quiet = ["-c", "core.hooksPath=" + os.devnull]

    def clear():
        # Not `git worktree prune`: it would also drop the user's own worktrees on a disk that is not there now.
        # Git writes its path with forward slashes, on Windows too.
        if "worktree " + os.path.realpath(place).replace(os.sep, "/") in git("worktree", "list", "--porcelain").splitlines():
            git("worktree", "remove", "--force", place)

    clear()
    git(*quiet, "worktree", "add", "-q", "--detach", place, plan["base"])
    try:
        for name, revision, command in tries:
            if not command:
                print(f"not tried  {name}")
                continue
            git(*quiet, "checkout", "-q", "-f", "--detach", revision, cwd=place)
            git("clean", "-ffdxq", cwd=place)
            log, began = os.path.join(folder, "run-" + re.sub(r"[^\w.-]+", "-", name) + ".log"), time.time()
            with open(log, "wb") as handle:
                code = subprocess.run(command, shell=True, check=False, cwd=place, stdin=subprocess.DEVNULL, stdout=handle, stderr=subprocess.STDOUT).returncode
            print(f"{'passes' if code == 0 else f'FAILS ({code})'}  {name}  {time.time() - began:.0f}s" + ("" if code == 0 else f"  {log}"), flush=True)
            if code:
                failed.append(name)
    finally:
        clear()
    if "before the change" in failed:
        print("note: it already fails before the change, so the other failures may not come from the split")
    return any(name != "before the change" for name in failed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("start")
    one.add_argument("target")
    one.add_argument("--out")
    one.set_defaults(go=start)
    one = commands.add_parser("make")
    one.add_argument("folder")
    one.add_argument("--dry-run", action="store_true", help="check the plan and print the size of each part, without making branches")
    one.set_defaults(go=make)
    one = commands.add_parser("check")
    one.add_argument("folder")
    one.add_argument("--run", help="a command that must pass on every part, such as 'npm ci && npm test'")
    one.set_defaults(go=check)
    args = parser.parse_args(argv)
    try:
        return args.go(args) or 0
    except (Problem, OSError) as error:
        print(f"split_pr: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

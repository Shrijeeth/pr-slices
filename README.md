# pr-slices

A coding-agent plugin for reviewing pull requests that are too large to read line by line. Your agent looks at the change from several angles and puts them on one offline page: scope, architecture map with diffs, a sentence per file, findings, tests, screenshots, and a version you can listen to. You make the decision.

It follows the workflow in [How to review AI-generated code (6-Step Guide)](https://www.youtube.com/watch?v=otF2zoef_b4) by YK Sugi (Google Cloud Tech), who compares a large pull request to a watermelon: too big to eat whole, so slice it in a few different ways.

## Install

In Claude Code:

```bash
claude plugin marketplace add Shrijeeth/pr-slices
claude plugin install pr-slices@pr-slices
```

Or try it for one session, without installing:

```bash
git clone https://github.com/Shrijeeth/pr-slices
claude --plugin-dir ./pr-slices
```

For another agent that reads [Agent Skills](https://agentskills.io), copy `skills/review-pr/` into its skills folder.

You need git, Python 3.8+, and the [GitHub CLI](https://cli.github.com) signed in. There are no packages to install. Screenshots also need Chrome and Node.js.

## Use

```text
/pr-slices:review-pr https://github.com/owner/repo/pull/123
/pr-slices:review-pr main...my-branch
```

Or ask in your own words: "this PR is huge, help me review it", "what does this branch change, and is it tested?". Then keep asking questions about anything on the page. After the author pushes, ask for another review, and it covers what changed.

## From the video to the plugin

| In the video | Here |
|---|---|
| Does it need to be this big? Split or simplify first | A size triage by area, with lockfiles, generated files and identical copies set aside, then a decision: fits, split (with the proposed PRs) or simplify |
| 1. One-shot AI review comments | Existing review threads and checks are pulled in. The agent runs its own review and opens the code behind each finding |
| 2. Interactive review: a sentence per file, then questions | The Files slice, then questions in chat, answered with `path:line` |
| 3. Review the tests, `TESTING.md` | The Tests slice: command, what it proves, what it covers, and the changed files nothing covers |
| 4. Architecture graph and diff viewer | The Map slice: files in layers, laid out automatically, each opening its diff |
| 5. Visual QA by critics at several screen sizes | Phone, tablet and desktop screenshots, each inspected by a separate `visual-critic` agent |
| 6. Audio review | The Listen slice, read by your browser's on-device voices at 0.8× to 1.8× |
| Match the testing to the app | [VERIFY.md](skills/review-pr/VERIFY.md): interfaces, command-line tools, data, services, libraries, infrastructure |

Two things in the video are left out: recording video of the running app, and rendering the walkthrough as an MP4. The skill points to video skills for the second.

## What it will not do

- **Post, approve or merge by itself.** It drafts `github-review.json` and sends it only when you ask, always as a comment.
- **Run the pull request's code without asking,** unless you wrote it.
- **Send your code anywhere extra.** The page makes no network requests; its content policy blocks them. Your agent still sends what it reads to its model, as usual.
- **Show a review that does not match the code.** The build fails on a missing file summary, an unknown path, a line that does not exist, or a review of an older commit.

## How it works

```text
collect ──> pr.json, diff.patch, checkout/     facts, from git and gh
agent   ──> review.json                        judgement
build   ──> index.html, github-review.json     checked against the facts
```

`collect` fetches the two commits directly, because GitHub's diff endpoint refuses pull requests over 300 files, and usually those over 20,000 lines. Everything goes to `~/.cache/pr-slices/<owner-repo-number>/`, which is safe to delete.

## Develop

```bash
npm ci
npm run check-frontmatter
npm test
claude plugin validate .
```

The first three also run in GitHub Actions on every pull request and every push to `main`. Node.js is needed only for the frontmatter check, not to use the plugin.

[MIT](LICENSE)

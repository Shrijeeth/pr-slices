# pr-slices

A coding-agent plugin for reviewing pull requests that are too large to read line by line. It can also [split one into small ones](#split-a-pull-request), and [get an app running locally](#get-an-app-running-locally), so there is something to look at. Your agent looks at the change from several angles and puts them on one offline page: scope, what changes for existing users, architecture map with diffs, a sentence per file, findings, tests, screenshots, and a version you can listen to. You make the decision.

[![Walkthrough of a review page: the summary, a finding opened at its line, what changes for users, screens before and after with a slider, the map, and switching looks and layouts](docs/demo.gif)](https://shrijeeth.github.io/pr-slices/)

**[Open this review yourself](https://shrijeeth.github.io/pr-slices/)**, no install needed. It is this plugin's review of [its own redesign](https://github.com/Shrijeeth/pr-slices/pull/6), just before the fixes it led to: twelve findings, what changes for people who used the old page, tests that were run, and phone, tablet and desktop screens checked by separate critics.

It follows the workflow in [How to review AI-generated code (6-Step Guide)](https://www.youtube.com/watch?v=otF2zoef_b4) by YK Sugi (Google Cloud Tech), who compares a large pull request to a watermelon: too big to eat whole, so slice it in a few different ways.

## Install

Every agent gets the same skills. Only the install command differs.

| Agent | Install | Start a review with |
|---|---|---|
| Claude Code | `claude plugin marketplace add Shrijeeth/pr-slices`<br>`claude plugin install pr-slices@pr-slices` | `/pr-slices:review-pr <PR url>` |
| Codex | `codex plugin marketplace add Shrijeeth/pr-slices`<br>`codex plugin add pr-slices@pr-slices` | `$pr-slices:review-pr <PR url>` |
| GitHub Copilot CLI | `copilot plugin marketplace add Shrijeeth/pr-slices`<br>`copilot plugin install pr-slices@pr-slices` | `/review-pr <PR url>` |
| Antigravity CLI | `agy plugin install https://github.com/Shrijeeth/pr-slices` | `/review-pr <PR url>` |
| Gemini CLI | `gemini extensions install https://github.com/Shrijeeth/pr-slices` | Ask for a review of the PR |
| Devin CLI | `devin plugins install Shrijeeth/pr-slices` | `/pr-slices:review-pr <PR url>` |
| Cursor | `npx skills add Shrijeeth/pr-slices -a cursor` | Ask for a review of the PR |
| OpenClaw | `npx skills add Shrijeeth/pr-slices -a openclaw -g` | Ask for a review of the PR |

Full reviews have been run in Claude Code and Copilot CLI. In Codex, Antigravity, Gemini CLI and OpenClaw, only the install has been tested. Devin's plugin install and loading the skill in Cursor have not been tested. If you try one, please [say how it went](https://github.com/Shrijeeth/pr-slices/issues).

Google replaced Gemini CLI with Antigravity CLI in June 2026, so prefer Antigravity if you are choosing between them.

For Copilot in VS Code, cloud agents, or any other agent that reads [Agent Skills](https://agentskills.io), run this in your project. It copies the skills to `.agents/skills/`, which you can commit for your team:

```bash
npx skills add Shrijeeth/pr-slices
```

You need git, Python 3.8+, and the [GitHub CLI](https://cli.github.com) signed in. There are no packages to install. Screenshots also need Chrome, Node.js and a running copy of the app: a local setup, or a staging or preview link that runs the pull request's code. Without one, the page says that nobody looked at the screen, and what it needs. The page itself opens in any current Chrome, Safari or Firefox.

## Use

Give it a pull request (`https://github.com/owner/repo/pull/123`) or a range (`main...my-branch`), using the command for your agent in the table above. Or ask in your own words: "this PR is huge, help me review it", "what does this branch change, and is it tested?". In Codex, always name the skill: since version 0.176 its CLI does not show the model what each skill is for. Then keep asking questions about anything on the page. After the author pushes, ask for another review, and it covers what changed.

## Split a pull request

When a review says "split this first", the `split-pr` skill does it. In Claude Code it is `/pr-slices:split-pr <PR url>`; elsewhere, ask for it: "split this PR", "my branch is too big to review". Your agent proposes the parts, and you approve them before anything is made.

- **Not a line of new code.** Every part is made of pieces of your change, down to single hunks, and the last part has to equal your original exactly. A plan that loses or repeats a piece is refused.
- **Each part has to work alone.** Your build and tests run on every one, in a separate checkout.
- **Your work stays as it is.** Your branch, open files and staged changes are not touched, and nothing is pushed unless you ask.
- **Ready to merge in order.** When you do ask, it opens one pull request per part and joins them into a [GitHub stack](https://docs.github.com/en/pull-requests/get-started/about-stacked-prs), so GitHub moves the rest up as each one is merged. Merge those with `gh stack merge <number>`: `gh pr merge` refuses them.

Some changes are better left whole, and then it says so.

## Get an app running locally

The `local-setup` skill sets up any app on your machine and proves it works. In Claude Code it is `/pr-slices:local-setup`; elsewhere, ask for it: "get this running locally", "start all our microservices".

- **It uses your project's own setup first,** and only adds what is missing, in a `local/` folder.
- **Microservices** run in Docker behind one nginx address, with their databases and queues. The service you are editing can run in your editor instead, by changing one setting.
- **A single service** gets no proxy: it runs on your machine, and only its database and queue run in Docker.
- **Web, mobile, desktop, command-line and data projects** each have their own [notes](skills/local-setup/APPS.md), such as how an Android phone reaches your machine.
- **It is careful with your machine.** It asks before installing anything, opens ports to your machine only, never connects to production, and leaves other projects' containers alone.

You need Docker with Compose for the services. Microservices are tested on every change, in Docker on Linux: the [template stack](skills/local-setup/assets/stack/compose.yaml) must start, keep its data and hand one service over to your editor. The mobile, desktop and Windows advice comes from official documentation and has not been tested.

## What changes for the people already using it

Code can be correct and tested, and still refuse something that worked yesterday. So every review has a Behaviour part, before the findings, with a before and after for each change:

- **In two tables.** One says what people will notice, in words that need no code. The other says what callers, services and operators will notice. Each can be saved as an image to share.
- **With the facts to decide on.** Each row says who is affected, whether it can be switched off, whether the description mentions it, and the lines of old and new code behind it.
- **Never skipped silently.** The page does not build unless both kinds have rows or a reason. A change that affects everyone and is missing from the description has to be a finding.

## The page is yours to arrange

The page follows the order of a review: a **Summary** to decide from, **what changes** (Behaviour and Screens), **is it safe** (Findings and Tests), and **the code** (Files, as a list or a map). How it looks is up to you, under **Display**. It switches live, and the page remembers it. Your place and your ticks stay put.

- **Three layouts.** *Workbench* has the parts in a sidebar, and the files beside the code while you read. *Guided* leads you through one part at a time, with nothing locked. *Tabs* is the plainest.
- **Nine looks.** *This project* is made for each repository from the brand colour in its own files, at a fixed lightness so it stays readable. The others range from plain monochrome to a Swiss railway station.
- **Riskiest files first.** Reviewers can miss more in files they reach last: in [one experiment](https://arxiv.org/abs/2208.04259), the odds of spotting one kind of bug were 64% lower. So files with findings, open threads, no tests or large changes come first, and each says why. You can also sort by largest, tests first, part by part or A to Z.
- **Keys.** `J` and `K` move between files, `X` marks one reviewed and opens the next, and `?` lists the rest.

## From the video to the plugin

| In the video | Here |
|---|---|
| Does it need to be this big? Split or simplify first | The Summary: a size triage by area, with lockfiles, generated files and identical copies set aside, then a decision: fits, split (with the proposed PRs, which `split-pr` can make) or simplify |
| 1. One-shot AI review comments | Existing review threads and checks are pulled in. The agent runs its own review and opens the code behind each finding |
| 2. Interactive review: a sentence per file, then questions | The Files list, then questions in chat, answered with `path:line` |
| 3. Review the tests, `TESTING.md` | The Tests part: command, what it proves, what it covers, and the changed files nothing covers |
| 4. Architecture graph and diff viewer | The map in Files: layers, laid out automatically, each opening its diff |
| 5. Visual QA by critics at several screen sizes | The Screens part: before and after at phone, tablet and desktop size, side by side or with a slider, and a recording. Each size is inspected by a separate critic, in a subagent where your agent has them |
| 6. Audio review | The Listen button in the Summary, read by your browser's on-device voices at 0.8× to 1.8× |
| Match the testing to the app | [VERIFY.md](skills/review-pr/VERIFY.md): interfaces, command-line tools, data, services, libraries, infrastructure |

One thing in the video is left out: rendering the walkthrough as an MP4. The skill points to video skills for that.

## What it will not do

- **Post, approve or merge by itself.** It drafts `github-review.json` and sends it only when you ask, always as a comment.
- **Run the pull request's code without asking,** unless you wrote it.
- **Send your code anywhere extra.** The page makes no network requests; its content policy blocks them. Your agent still sends what it reads to its model, as usual.
- **Show a review that does not match the code.** The build fails on a missing file summary, a missing answer on behaviour changes, an unknown path, a line that does not exist, or a review of an older commit.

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
npm run test:stack                                      # needs Docker
npm run test:backing                                    # needs Docker, and about 3 GB of images
npx playwright install ffmpeg && npm run test:browser   # needs Chrome
npx playwright install webkit firefox && PAGE_BROWSER=webkit node --test tests/test_page.mjs   # Safari's engine; or firefox
claude plugin validate .
```

All but the last also run in GitHub Actions on every pull request and every push to `main`. Node.js is needed only for these checks and for screenshots, not to review.

One `skills/` folder serves every agent. Three small manifests point at it, and a test keeps their name, version and description the same:

| File | Read by |
|---|---|
| `.claude-plugin/` | Claude Code, Codex, Copilot's marketplace, Devin |
| `plugin.json` ([Agent Plugins](https://agent-plugins.org) standard) | Antigravity, Cursor, Copilot |
| `gemini-extension.json` | Gemini CLI |

[MIT](LICENSE)

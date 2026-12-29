# review.json

Write this file in the folder `collect` made. Paths are always full repository paths, as in `pr.json`. Wrap code in backticks. Unknown fields are rejected, so a typo cannot hide a finding.

```json
{
  "head": "full head commit from pr.json",
  "recommendation": "approve | approve after fixes | request changes | split first",
  "summary": "What the change does and the one thing the reader must know. Two to four sentences.",
  "scope": {
    "decision": "fits | split | simplify",
    "reason": "Why, in one or two sentences.",
    "split": [{"title": "A pull request that works alone", "files": ["src/a.py"]}]
  },
  "files": {"src/a.py": "One sentence: what this file does in the change."},
  "layers": [{"name": "HTTP handlers", "files": ["src/a.py"]}],
  "edges": [{"from": "src/a.py", "to": "src/b.py", "label": "calls to save the order"}],
  "behaviour_changes": [{
    "kind": "business | technical",
    "where": "New entry",
    "case": "More than 50 lines, including file import",
    "before": "Saved",
    "after": "Refused",
    "affects": "all users | new feature only",
    "switch": "none, or the flag or permission that controls it",
    "stated": true,
    "before_at": "src/entries/save.py:120",
    "after_at": "src/entries/validate.py:35"
  }],
  "no_behaviour_changes": {"technical": "Only for a kind with no rows: why there are none."},
  "findings": [{
    "severity": "high | medium | low",
    "confidence": "confirmed | plausible",
    "path": "src/a.py",
    "line": 42,
    "title": "The problem in one line",
    "detail": "What input or state triggers it, what goes wrong, and the fix."
  }],
  "tests": [{
    "suite": "tests/test_a.py",
    "command": "pytest tests/test_a.py",
    "result": "passed | failed | not run",
    "verifies": ["An expired token is refused"],
    "covers": ["src/a.py"]
  }],
  "screens": [{"name": "Phone, 390 px", "image": "screens/phone.png", "before": "screens/before/phone.png", "video": "screens/phone.webm", "issues": ["The bar covers the total"]}],
  "no_screens": "Only when screens is empty: why. No user interface changed.",
  "no_before": "Only when a screen has no before: why. The page is new.",
  "listen": ["One spoken paragraph."],
  "not_checked": ["The migration was not run against real data."]
}
```

| Field | How to fill it |
|---|---|
| `files` | One sentence for every file except the ones set aside. Say what it does, not "updates the file". When many files in a folder are alike (fixtures, icons, translations), one sentence can cover them: use the folder with a trailing slash, `"src/icons/"`. Give any file that differs its own sentence, and never cover a folder you did not sample. |
| `layers` | Required, and only for changed files: name an unchanged caller in a finding or a behaviour change. Two to six, ordered from what starts the work to what it ends in. Name them after this project, not a template. Include every file of a small change, and only the 10 to 20 that explain a large one. |
| `edges` | Only calls, imports or data flow you saw in the code. The label reads as "from *label* to". |
| `behaviour_changes` | What existing users and callers will notice. See [below](#behaviour-changes). |
| `no_behaviour_changes` | For each kind, give this or rows, never both. The page shows the reason, so be exact: "Only the build scripts changed", not "None". |
| `severity` | `high`: data loss, a security hole, or a broken main path. `medium`: wrong in a case that will happen. `low`: worth fixing, harmless today. Leave out style. |
| `line` | A line of the file at the head commit. Leave it out for deleted files or whole-file points. |
| `covers` | Changed files whose behaviour the assertions would catch breaking. Fill it in even for `not run`: it says what the tests are for, and `result` says whether they ran. |
| `screens` | One per size, from `capture.mjs`, with what the critics saw and you confirmed. The page shows one at a time, so start each `name` with the size, and add the page or state when there are several: "Phone, 390 px, settings". `before` is the same page, size and state in the old version. `video` is optional. |
| `no_before` | Why a screen has no `before`: "The page is new", or "The base branch does not start without a database that is not set up here". |
| `no_screens` | Give this or `screens`, never both. The page shows the reason, so be exact: "No user interface changed", or "The app needs a database that is not set up here, and there was no staging link". If files that affect the screen changed, the page adds what the check needs. |
| `split`, `edges` | Optional, except that `split` is required when the decision is `split`. `build` lists the files on the map with no edge: connect the ones you saw connected in the code. |
| `listen` | Four to eight paragraphs of two to four sentences, for someone not looking at a screen: what it is, how it flows, what changes for existing users, what to worry about, what you suggest. Mention every change that affects all users. No code symbols or paths; say "the fetch script". |
| `not_checked` | Everything skimmed, skipped or not run. Use `[]` only when it is true. |

## Behaviour changes

One row per case that worked one way before the pull request and works another way after it. A new feature is not a row; what it does to the people and code that were there before is. Consider both kinds every time:

- **Business:** what people using the product will notice. Actions now refused or allowed, limits, required fields, approvals and permissions, calculations and totals, messages, steps added to or removed from a flow. Write it for someone who does not read code: "Cheque without a number", never `cheque_no is None`.
- **Technical:** what other code, services and operators will notice. Response shapes and status codes, defaults, errors that callers handle, retries and repeated calls, performance, database migrations, events, configuration and secrets, deploy order, rollback.

A new refusal is often both: business for the person saving, technical for the code that calls the endpoint. Give it a row in each, in that reader's words.

| Field | How to fill it |
|---|---|
| `where`, `case` | The screen, command or endpoint, and the exact situation. One case per row. |
| `before`, `after` | What happens, in a few words: "Saved, marked as not valid", "Refused, with the difference". |
| `affects` | `all users`: anyone, or any code, using what was already there. `new feature only`: nobody who ignores the new feature. |
| `switch` | The flag, setting or permission that turns it off, or only `none` if it is live on deploy. |
| `stated` | `true` only if the description says it (for a range, the commit messages: `body` in `pr.json`). If it is `false` and affects all users, `build` requires a finding with the same path and line as `after_at`, or in the same file when there is only `before_at`. The finding has to say that the description leaves this out: `build` checks only the place, and prints which finding it matched to each change, so read that list. |
| `before_at` | `path:line` in the base commit, under the file's old name. Point to where the old behaviour ended, such as the line that saved, not to the line that was edited: finding it proves that the rule was not already there. |
| `after_at` | `path:line` in the head commit, where the new behaviour happens. Leave out one of the two only when there is no such line, as for deleted code or deploy order. |

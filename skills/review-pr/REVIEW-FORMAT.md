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
  "screens": [{"name": "Phone, 390 px", "image": "screens/phone.png", "video": "screens/phone.webm", "issues": ["The bar covers the total"]}],
  "no_screens": "Only when screens is empty: why. No user interface changed.",
  "listen": ["One spoken paragraph."],
  "not_checked": ["The migration was not run against real data."]
}
```

| Field | How to fill it |
|---|---|
| `files` | One sentence for every file except the ones set aside. Say what it does, not "updates the file". When many files in a folder are alike (fixtures, icons, translations), one sentence can cover them: use the folder with a trailing slash, `"src/icons/"`. Give any file that differs its own sentence, and never cover a folder you did not sample. |
| `layers` | Required. Two to six, ordered from what starts the work to what it ends in. Name them after this project, not a template. Include every file of a small change, and only the 10 to 20 that explain a large one. |
| `edges` | Only calls, imports or data flow you saw in the code. The label reads as "from *label* to". |
| `severity` | `high`: data loss, a security hole, or a broken main path. `medium`: wrong in a case that will happen. `low`: worth fixing, harmless today. Leave out style. |
| `line` | A line of the file at the head commit. Leave it out for deleted files or whole-file points. |
| `covers` | Changed files whose behaviour the assertions would catch breaking. Fill it in even for `not run`: it says what the tests are for, and `result` says whether they ran. |
| `screens` | One per size, from `capture.mjs`, with what the critics saw and you confirmed. `video` is optional. |
| `no_screens` | Give this or `screens`, never both. The page shows the reason, so be exact: "No user interface changed", or "The app needs a database that is not set up here, and there was no staging link". If files that affect the screen changed, the page adds what the check needs. |
| `split`, `edges` | Optional, except that `split` is required when the decision is `split`. `build` lists the files on the map with no edge: connect the ones you saw connected in the code. |
| `listen` | Four to eight paragraphs of two to four sentences, for someone not looking at a screen: what it is, how it flows, what to worry about, what you suggest. No code symbols or paths; say "the fetch script". |
| `not_checked` | Everything skimmed, skipped or not run. Use `[]` only when it is true. |

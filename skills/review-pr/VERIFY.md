# Matching checks to the kind of app

Everything here runs the pull request's code, so rule 3 applies: ask first unless the user wrote it. Run from a copy the user already works in, or from `checkout/`, which is disposable: leftovers there do no harm.

| The change is in | Check it with | Look for |
|---|---|---|
| A user interface | Browser tests, plus the screenshots below | Overlaps, cut-off text, empty, loading and error states |
| A command-line tool | The real command, driven in `tmux` when it is interactive | Exit codes, stderr, piped input, no terminal, Ctrl-C |
| A data pipeline | Small sets of varied data, then volume | Empty input, nulls, duplicates, wrong types, non-Latin text, time zones, a re-run, 10 to 100 times the usual size |
| An API or service | Requests against a local instance | Missing permission, bad input, a repeated request, a dependency timing out |
| A library | A small caller that uses only the public interface | Breaking changes, defaults, errors callers can act on |
| Prompts, agent skills or graders | The eval cases, or the prompt tried by hand with and without the change; each grader against one good and one bad answer | Instructions that conflict, a grader that passes wrong answers or fails right ones, results claimed for models that were not run |
| Infrastructure or a migration | A plan or dry run, never an apply | Deletions, replacements, locks, a way back |

If the matching tests do not exist, say which one test would catch the most and offer to write it. When the project has no guide to its tests, offer to turn your test map into a `TESTING.md`. Do not add either unasked.

## Driving an interactive command-line tool

```bash
tmux new-session -d -s review -x 100 -y 30 '<command>'
tmux send-keys -t review 'some input' Enter
tmux capture-pane -p -t review
tmux kill-session -t review
```

## User interfaces

1. Get a running copy of the app, and note the pages and states the change affects. Either:
   - **Local:** start it the way its README says. If it has no working setup, the `local-setup` skill can make one.
   - **Staging or preview link:** use one the user gave you. If you find one in the pull request, ask before opening it. Make sure it runs the head commit, because staging often runs the main branch and would show the old screens. If you cannot tell, say so in `not_checked`. Other people may share its data, so look and navigate only: do not submit, send or delete anything without asking.

   The recorder opens a fresh browser that is not signed in. If the pictures show a login page, they do not count: ask the user for a test account, sign in from the steps file, and read the password from an environment variable, never from the file.
2. Capture each page at three sizes. This uses the Chrome already installed. The first run downloads the `playwright` npm package, and recording needs its small ffmpeg (`npx -y playwright install ffmpeg`), so ask if they are not there yet.

   ```bash
   npx -y -p playwright node <skill-dir>/scripts/capture.mjs <local, staging or preview URL> "<output folder>/screens"
   ```

   Each size gives `phone.png` (the whole page), `phone.webm` (a recording) and `phone-1.png`, `phone-2.png`... (moments from it, in order). It also prints sideways scrolling, console errors and failed requests. Those are facts: report them.

   By default it only scrolls. To open the menu, fill the form or reach the state the change is about, write a steps file in the output folder and add `--steps <file>`:

   ```js
   export default async (page, moment) => {
     await page.getByRole("button", { name: "Menu" }).click();
     await moment();
   };
   ```

   `phone.png` then shows the whole page where the steps ended. If the app scrolls a panel instead of the window, that picture shows only the top of the panel: end with `await scroll();`, the third argument, which goes through the panel and takes moments.
3. Take the same pictures of the old version, so the reader can compare. Skip this only if the page is new or the old version cannot run, and say which in `no_before`.
   - **Local:** put the base commit beside the checkout. `<base>` is in `pr.json`. The first two lines clear away the copy from an earlier review, which can be out of date.

     ```bash
     git -C "<output folder>/checkout" worktree remove --force ../before 2>/dev/null
     git -C "<output folder>/checkout" worktree prune
     git -C "<output folder>/checkout" worktree add --detach ../before <base>
     ```

     Start it the same way, on another port. It has only what is in git, so install its dependencies and copy the local settings it needs, such as `.env`. If the new version changes the database, give the old one its own. Stop it after the recording.
   - **Staging or preview link for the new version:** use staging or production for the old one, if it still runs the base branch. The rules above apply there too.

   Use the same account, data and steps, and write to `"<output folder>/screens/before"`. If a step needs something that only the new version has, write a second steps file that ends just before it: a step that fails ends the recording at every size. Add each picture as `before` to the screen of the same size.
4. Give each size to its own critic: a subagent told to follow [CRITIC.md](CRITIC.md), with the image paths, the moments in order, the screen size and what each screen is for. Give it read-only tools if you can choose. Do not tell it what you expect to be wrong. If there is an old picture, give it too, and say which is which. Without subagents, follow CRITIC.md yourself, one size at a time.
5. Check each reported issue in the image yourself, then put it in `screens`. If it traces to a changed line, add a finding too.
6. Fix issues only on the user's own branch and when asked. Take the same screenshot again to show the fix.

Screenshots and recordings miss focus order, screen readers and slow networks. Unless you tested those, list them in `not_checked`, and tell the user which two or three things to click through themselves.

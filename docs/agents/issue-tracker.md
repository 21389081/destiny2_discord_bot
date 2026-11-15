# Issue tracker: GitHub

Issues and specs for this repo live as GitHub issues. Use the `gh` CLI for issue operations. Configure a GitHub remote before using these commands.

## Conventions

- Create: `gh issue create --title "..." --body "..."`
- Read: `gh issue view <number> --comments`; fetch labels when triaging.
- List: `gh issue list --state open --json number,title,body,labels,comments`, with suitable label and state filters.
- Comment: `gh issue comment <number> --body "..."`
- Add or remove labels: `gh issue edit <number> --add-label "..."` or `--remove-label "..."`
- Close: `gh issue close <number> --comment "..."`

Run `gh` inside the repository after its GitHub remote is configured.

## Pull requests as a triage surface

**PRs as a request surface: no.** Change this to `yes` if external PRs should enter the triage queue.

When enabled, read PRs with `gh pr view <number> --comments` and `gh pr diff <number>`. List open PRs and keep external authors (`CONTRIBUTOR`, `FIRST_TIME_CONTRIBUTOR`, or `NONE`). Use `gh pr comment`, `gh pr edit`, and `gh pr close` for changes. Resolve a bare `#<number>` as a PR first, then as an issue.

## When a skill says "publish to the issue tracker"

Create a GitHub issue.

## When a skill says "fetch the relevant ticket"

Run `gh issue view <number> --comments`.

## Wayfinding operations

The map is one issue labeled `wayfinder:map`; child tickets are GitHub sub-issues where supported. Otherwise, link them from a task list in the map and include `Part of #<map>` in each child. Label children `wayfinder:<type>` (`research`, `prototype`, `grilling`, or `task`).

Use GitHub's native issue dependencies for blockers where available; otherwise, add `Blocked by: #<n>` near the top of the child issue. The frontier is the map's first open, unblocked, unassigned child in map order. Claim it with `gh issue edit <n> --add-assignee @me`. To resolve it, comment with the answer, close it, and add a short result with a link to the map's decisions.

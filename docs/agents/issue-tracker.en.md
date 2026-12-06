# Issue Tracker Rules

[简体中文](issue-tracker.md)

This repository tracks tasks and specs in GitHub Issues (`muzijin701/matlab-shell`) via the `gh` CLI.

## Conventions

- **Verify target repo**: Confirm `muzijin701/matlab-shell` with `gh repo view --json nameWithOwner` before creating an issue.
- **Create / view / list**: Use `gh issue create`, `gh issue view <number> --json number,title,body,labels,comments`, and `gh issue list --state open`.
- **Hierarchy and blocking**: Prefer native GitHub sub-issues (`--parent` / `--add-sub-issue`) and issue dependencies (`--blocked-by` / `--add-blocked-by`); fall back to `Part of #<parent>` or `Blocked by: #<n>` at the top of the body if unavailable.
- **Comment, label, and close**: Post an explanation via `gh issue comment` before calling `gh issue close`; manage labels with `gh issue edit --add-label` / `--remove-label` per [Triage labels](triage-labels.en.md).
- **PR triage**: PRs as a request surface: no.

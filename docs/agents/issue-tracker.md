# Issue 跟踪规则

[English](issue-tracker.en.md)

本仓库使用 GitHub Issues（`muzijin701/matlab-shell`）跟踪任务与需求，统一通过 `gh` CLI 操作。

## 常用约定

- **核对目标仓库**：首次创建 Issue 前用 `gh repo view --json nameWithOwner` 确认指向 `muzijin701/matlab-shell`。
- **创建 / 查看 / 列表**：`gh issue create`、`gh issue view <编号> --json number,title,body,labels,comments`、`gh issue list --state open`。
- **父子与阻塞关系**：优先使用 GitHub 原生 sub-issue（`--parent` / `--add-sub-issue`）与依赖阻塞（`--blocked-by` / `--add-blocked-by`）；不可用时在正文顶部写 `Part of #<父编号>` 或 `Blocked by: #<编号>`。
- **评论、标签与关闭**：先 `gh issue comment` 说明原因，再 `gh issue close`；标签调整用 `gh issue edit --add-label` / `--remove-label`，见 [标签规则](triage-labels.md)。
- **PR 分诊**：本仓库不将外部 PR 作为默认需求分诊入口（PRs as a request surface: no）。

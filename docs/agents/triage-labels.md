# 分诊标签规则

[English](triage-labels.en.md)

`muzijin701/matlab-shell` 使用以下五个状态标签：

| 标签 | 含义 |
| --- | --- |
| `needs-triage` | 等待维护者评估 |
| `needs-info` | 等待反馈者补充信息 |
| `ready-for-agent` | 规格明确，可由 Agent 实施 |
| `ready-for-human` | 需要人工实施或真机 MATLAB 验证 |
| `wontfix` | 关闭，无后续计划 |

- 已分诊的 Issue 应带一个状态标签和一个类别标签（`bug` 或 `enhancement`）。
- 切换状态时替换原状态标签，保留类别标签与其他无关标签；如发现状态标签冲突，先向维护者确认后再更新。详见 [Issue 规则](issue-tracker.md)。

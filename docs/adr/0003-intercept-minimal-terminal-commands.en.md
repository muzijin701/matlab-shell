---
status: accepted
---

# Intercept Only Minimal Standalone Terminal Commands (exit, quit, clc)

[简体中文](0003-intercept-minimal-terminal-commands.md)

Under the official MATLAB Engine API for Python ([ADR-0001](0001-use-matlab-engine-api.en.md)), a headless **Managed Session** has no Desktop Command Window, so forwarding `clc` to it is a silent no-op, while forwarding `exit` or `quit` in a **Shared Session** would shut down an external MATLAB Desktop rather than detaching the terminal client. Therefore, `matlab-shell` intercepts only standalone top-level `exit`, `quit`, and `clc` (with optional trailing semicolon) at the interactive prompt, and removes the redundant `.clear` **Meta-Command** so clearing always uses `clc`.

## Considered Options

- **Minimal standalone allowlist with Shared Session `clc` forwarding (chosen)**: Intercept only standalone `exit`, `quit`, and `clc` as **Intercepted Commands**, and drop `.clear`. `exit` / `quit` exit a **Managed Session** or detach cleanly from a **Shared Session** without closing MATLAB Desktop. `clc` always clears the local **Command Area** and, when attached to a **Shared Session**, also forwards `clc` to the **Session** so the external MATLAB Desktop Command Window clears in sync.
- **Terminal-local `clc` plus separate `.clear` Meta-Command**: Keeps `clc` from clearing MATLAB Desktop, but breaks user expectations of a shared command window and duplicates clearing across two commands.
- **Rewriting compound statements or hooking private MVM events**: Fragile parsing of arbitrary MATLAB code or reliance on undocumented internal MATLAB interfaces rejected in [ADR-0001](0001-use-matlab-engine-api.en.md).

## Consequences

- `clc` synchronization in a **Shared Session** is one-way (`matlab-shell` → MATLAB Desktop): the official MATLAB Engine API does not expose Desktop Command Window clear events, so running `clc` inside MATLAB Desktop cannot automatically clear `matlab-shell`'s **Command Area**.
- If forwarding `clc` to a **Shared Session** fails (for example, if the session is unreachable), local clearing still succeeds and a brief error is reported.
- All other MATLAB commands (`clear`, `whos`, `cd`, etc.), compound lines (such as `x = 1; clc`), and `.m` scripts are forwarded unmodified to the **Session**; `clc` inside `.m` scripts remains a no-op under a headless **Managed Session**.

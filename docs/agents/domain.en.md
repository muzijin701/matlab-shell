# Domain Documentation Guide

[简体中文](domain.md)

This repository uses a single-context domain documentation layout. Before exploring code or proposing design changes, read in order:

1. Root [GLOSSARY.en.md](../../GLOSSARY.en.md): canonical domain terms and avoided synonyms.
2. [docs/adr/](../adr/): Architecture Decision Records relevant to your change.

## Rules

- Use the canonical terms from `GLOSSARY.en.md` in issue titles, proposals, tests, and docs instead of drifting to synonyms.
- Add to `GLOSSARY.en.md` or create an ADR only when stable terms or hard-to-reverse trade-offs crystallize; keep implementation details out of the glossary.
- If a proposal contradicts an existing ADR, call out the conflict explicitly instead of silently overriding it.
- Keep Chinese `.md` and English `.en.md` counterparts in sync.

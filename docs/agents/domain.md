# Domain Docs

Use a single-context layout for this repository.

## Before exploring the codebase

- Read the root `CONTEXT.md` when it exists.
- Read relevant decisions under `docs/adr/` when the directory exists.
- If either is absent, continue without creating it upfront. The domain-modeling skill creates domain documentation when terms or decisions are resolved.

## Layout

- `CONTEXT.md`: domain vocabulary at the repository root.
- `docs/adr/`: architecture decisions at the repository root.

Use the vocabulary defined in `CONTEXT.md` in issues, proposals, hypotheses, and tests. If a needed concept is missing, note it for domain modeling. Explicitly flag any proposed change that conflicts with an existing ADR.

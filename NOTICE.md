# Attribution and reuse boundary

This application reuses unmodified files from Sierra Research's tau2-bench
repository at commit `9daa383b5fe51615248e320759c86a9e100ba5fa`.

- Original repository: https://github.com/sierra-research/tau2-bench
- Original license: [vendor/tau2/LICENSE](vendor/tau2/LICENSE), retained verbatim.
- Exact copied files and SHA-256 digests: [vendor/tau2/UPSTREAM.json](vendor/tau2/UPSTREAM.json).
- The upstream `tool.py` itself records adaptation from BerriAI/APPL; that header is retained.

The vendored subset provides the actual airline models, read tools, and detached
flight-change price calculation used by this application. It does not constitute
an installed complete benchmark, user simulator, runner, or scoreboard.

New application code adds: synthetic fixtures, transactional storage, ownership
checks, versioned offers, explicit confirmations, atomic inventory/account changes,
conversation orchestration, offline typed extraction, optional model extraction,
policy retrieval and rank fusion, workbench assets, local review cases, and tests.

The five short extended policy clauses and all `AF*`/`SIM*` examples are explicitly
fictional. They are not actual airline fare rules. Native task files are retained
for provenance/reference, not used as hidden answers by the application.

The optional native-track adapter uses an unchanged complete upstream environment
and does not claim that its checklist is a mature or measured agent improvement.
Extended simulator results must never be labeled native tau-bench leaderboard scores.

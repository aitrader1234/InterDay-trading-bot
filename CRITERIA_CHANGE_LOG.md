# Success-criterion change log

## User-directed removal of the 100-trade minimum

- Recorded: 2026-12-05 UTC.
- Change: At the user's instruction, omit the minimum of 100 trades from future exploratory screening and strategy-ranking summaries.
- Timing: This instruction came after 144 result IDs had been logged on the reused research sample. It is a post-result change, not a pre-registered criterion.
- Historical record: Do not rewrite frozen candidate files, prior result JSON, or scorecards. They continue to report the original six-criterion standard for historical comparability.
- Current baseline: MCD-01 with the 14:00 exit still fails other criteria: it trails same-window buy-and-hold, is below the 95th percentile of matched random timing at both costs, and exceeds the five-best-day concentration cap. Removing the trade-count filter does not make it a pass.
- Scope: This change affects exploratory screening only. It does not authorize validation, holdout access, strategy activation in a paper account, broker connection, or orders.


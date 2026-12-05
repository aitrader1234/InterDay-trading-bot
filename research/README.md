# Research archive

Download [exploratory-research-records.zip](exploratory-research-records.zip). It contains all 48 frozen candidate specifications and SHA-256 freeze records, all 48 result JSON files (144 result IDs), the complete trial log and count audit, scorecards, literature and data-quality notes, and project status documents. The audit counts one repeated rule specification, so the 144 IDs represent 143 distinct exact rules.

## Provenance and limits

All experiments reused the same 44 complete IEX SPY one-minute sessions from the proposed 2020-07-27 to 2021-12-31 research window. They are exploratory and repeatedly tuned against one small sample, not independent validation or holdout evidence. The archive includes no raw minute bars, credentials, or older A–V/W–Z strategy code.

The MCD-01/14:00 baseline still fails the buy-and-hold, matched-random, and five-best-day concentration requirements. No candidate has passed all six criteria.

## Reading order

1. Open `audit/DATA_RULE.md` and `audit/COVERAGE_AUDIT_RESEARCH.md` for data eligibility.
2. Open `audit/TRIAL_COUNT_AUDIT.md` and `audit/DEVELOPMENT_SCORECARD_144.md` for search breadth and aggregate results.
3. Open `audit/ACTIVE_RESEARCH_BASELINE.md` for the MCD baseline and status.
4. Inspect `frozen/`, `freezes/`, and `results/` inside the archive for exact rules, hashes, and outcomes.

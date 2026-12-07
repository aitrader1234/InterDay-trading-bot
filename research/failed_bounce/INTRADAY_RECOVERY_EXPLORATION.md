# Intraday recovery exploration

Use only the same 44 previously used complete SPY IEX development sessions, with the existing pinned loader. This exploratory batch cannot establish out-of-sample profitability.

From 10:30 through 13:30 ET inclusive, check every five minutes for a session down at least 40 or 75 bps from its opening price at the signal close, and a rebound of at least 15 bps from the lowest completed close in the last 30 bars including the signal bar. Take only the first qualifying signal per day whose scheduled exit fits in the session. Enter long at the open of the second bar after the signal and exit at the open 30, 60, or 120 minutes later. The six variants are the Cartesian product of the two drawdowns and three holds. Fixed $10,000 notional, no commission, stops or targets. The hypothesis is that a rebound after a substantial selloff may reflect exhausted selling, and longer holds could capture moves large enough to pay costs.

Report all six variants, trades, gross return and net returns at 5 and 10 bps per fill, including chronological halves. A positive result at both costs in both halves is the exploratory screen, with nonzero trade counts in both halves. Disclose all results and keep validation and holdout sealed.


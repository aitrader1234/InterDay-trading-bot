# SPY simulation rounds 16–65

Fifty fixed rounds: ten signed signal families, five thresholds each, in the order below. Each round runs follow/fade crossed with 60/120-minute holds, 200 configurations total. Research only on the 44 hash-pinned complete SPY IEX development sessions. Checks every five minutes from 10:35 to 13:15 ET, inclusive, after the signal bar closes. Trigger on absolute score at least the threshold with a nonzero score; direction is score sign or its opposite. First feasible trade per date. Enter at the second subsequent one-minute bar open, exit at open after hold, all within session. Fixed $10,000 simulated trade notional. Charge 5 and 10 bps at each fill, zero commission, borrow unmodeled. The outcome target is cumulative +7.5% at 10 bps per fill.

All inputs are completed bars. Unless noted, windows end on the signal bar. Bps uses multiplication by 10,000.

| Signal family | Score | Five thresholds |
|---|---|---|
| Candle bodies | Sum of 15 signed open-to-close bodies divided by sum of their absolute values | .2, .35, .5, .65, .8 |
| Up-close volume | Signed sum of volume weighted by sign of one-minute close return, divided by total volume over 30 bars | .1, .2, .3, .4, .5 |
| One-minute return asymmetry | 90th plus 10th percentile of last 30 close returns in bps, using sorted zero-based indices 26 and 3 | 1, 2, 3, 4, 5 |
| Price location skew | Mean close position in the 1-minute high-low range over 20 bars, transformed to −1 to +1; use zero for flat bars | .05, .10, .15, .20, .25 |
| Range center shift | Difference between the midpoint of the latest 15-bar high/low envelope and the previous 15-bar envelope, divided by the prior midpoint, in bps | 8, 12, 16, 20, 25 |
| Directional excursion | Latest 30-bar upper excursion from its first open less lower excursion from that open, divided by that open in bps | 10, 20, 30, 40, 50 |
| High-low trend agreement | Fractional displacement of the 10-bar high and 10-bar low vs previous 10 bars, in bps; score the smaller absolute displacement with common sign, zero for disagreement | 5, 10, 15, 20, 25 |
| Range-conditioned drift | Mean return in bps of 30 bars whose dollar range exceeds that window's median, less mean return of bars strictly below the median | 1, 2, 3, 4, 5 |
| Late versus early persistence | Sum of signs of latest 10 returns minus sum of signs of prior 20 returns divided by two | 3, 5, 7, 9, 11 |
| Path efficiency | Sum of last 30 one-minute bps returns divided by sum of absolute returns | .15, .25, .35, .45, .55 |

Output trade records, 5/10 bps net and chronological halves, 10 bps remove-best-day and top-five gross concentration, and 1,000 matched random strict wins at each cost. The existing scorer uses seed 91075, sampled uniformly on each trade's date with the same side and hold. Descriptive within-grid multiplicity check at 10 bps uses min(1, 200*(1+1000-wins)/1001), ties counted against the strategy. This correction addresses only this grid's matched-timing comparisons and does not account for the earlier adaptive search or establish out-of-sample significance. Keep all configurations in the report.

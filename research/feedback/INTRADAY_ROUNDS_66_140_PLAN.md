# SPY simulation rounds 66–140

Run 75 exploratory rounds on the same 44 complete hash-pinned SPY IEX development sessions. Use 15 signals in the stated order and thresholds 2, 5, 10, 15 and 25 bps for each. Each round follows or fades the signal sign and tests 90- and 180-minute holds (300 configurations). Trigger on absolute score at least the threshold. Check after completed five-minute boundaries from 10:35 to 13:15 ET. Take the first feasible signal per day. Entry at the second subsequent minute open and exit at the open after the hold, within session. Fixed simulated $10,000 notional, 5 and 10 bps per fill, zero commission, borrow excluded.

All windows end on the completed signal bar unless otherwise stated. Define R(k) as the close-to-close change across the last k minutes in bps. Scores:

1. R(5) minus one third of R(15).
2. R(15) minus one third of R(45).
3. R(30) minus twice R(15).
4. Latest five closes' mean divided by previous 20 closes' median, less one, in bps.
5. Latest five closes' median divided by previous 30 closes' mean, less one, in bps.
6. Close divided by the mean of the latest 20 open-close midpoints, less one, in bps.
7. Close divided by the latest 30 closes' exponentially weighted mean (alpha 0.15, initialized at the oldest close), less one, in bps.
8. Difference in the mean 1-minute body, in bps of each bar's open, between the final five and the previous ten bars, multiplied by five.
9. Difference in the mean 1-minute open-to-prior-close jump, in bps of prior close, between the final five and the previous ten bars, multiplied by five.
10. Median close of bars with above-median volume divided by the median close of bars with below-median volume, less one, in bps over 30 bars. Zero if either group is empty.
11. Difference in close-to-range midpoint distance between the latest five bars and the prior ten bars, each measured as mean bps of bar midpoint.
12. Recent 15 signed returns' median minus the preceding 15 median, multiplied by five.
13. Upper wick minus lower wick, as the mean of individual differences relative to each bar's open in bps over ten bars, multiplied by five.
14. Average close of the five highest-volume bars divided by the average close of the five lowest-volume bars, less one, in bps over 20 bars; volume ties use chronological order from oldest to newest.
15. R(20) minus the last 20 1-minute open-to-close returns summed in bps.

Save all IDs and trades, net at both costs, chronological halves, net removing the best day at 10 bps, gross-positive concentration, and 1,000 uniform matched timing comparisons per cost with seed 91075 from the shared scorer. The +7.5% target uses cumulative profit divided by fixed trade notional at 10 bps. Report a descriptive within-batch multiplicity check for the 300 random timing comparisons at 10 bps, with ties counted against the strategy and adjusted p-values capped at one. Related signals and reused data mean this batch cannot confirm a new-data edge.

# Distinct intraday simulation batch

Use only the 44 previously used complete SPY IEX sessions. All results are exploratory. Test the following three signal families, with two thresholds, two holds (60 and 120 minutes) and two direction settings (long only or short only), for 24 configurations. From 10:00 through 13:30 New York time, check every five minutes using completed bars. One trade per date and variant. Enter at the open of the second bar after the first qualifying signal with an in-session exit, then exit at the open after the specified hold. Fixed $10,000 notional, zero commission, no modeled borrow, no stops or targets.

- Opening range breakout: close exceeds the first 30 bars' high for longs or is below their low for shorts by 0 or 15 bps, measured as close divided by that boundary minus one. Tests continuation after clearing the opening range.
- VWAP reversion: close is at least 40 or 70 bps below session VWAP for longs or above it for shorts, and the latest close has moved back toward VWAP in price relative to the previous close. VWAP weights typical price (high + low + close)/3 by volume. Tests recovery after temporary pressure.
- Volume shock: latest bar volume at least 2 or 3 times the median of the preceding 20 bars, with a same-direction bar body of at least 10 bps of its open. Tests continuation following an unusually active price move.

Report counts and returns at 5 and 10 bps per fill, both chronological halves and net excluding the best day at 10 bps. Compare against 1,000 uniform same-date starts for the same duration and side at both costs, seed 77155 reset for each configuration. A return hit is +7.5% at 10 bps per fill, expressed as summed simulated net P&L divided by $10,000. A stronger exploratory result also requires positive halves, positive net without the best trade day, and at least 95% strict wins versus random timing at both costs. No formal validation or holdout access.


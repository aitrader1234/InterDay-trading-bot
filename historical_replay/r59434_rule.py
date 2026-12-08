"""R59434 rule shared by the Alpaca monitor and historical replay."""

SIGNAL_MINUTES = range(64, 225, 5)
ENTRY_DELAY = 2
EXIT_DELAY = 180
THRESHOLD_BPS = 24
LOOKBACK = 30


def residual_bps(closes):
    """Measure the last close against the exponential center of its window."""
    average = closes[0]
    for close in closes[1:]:
        average += .15 * (close - average)
    return (closes[-1] / average - 1) * 10_000

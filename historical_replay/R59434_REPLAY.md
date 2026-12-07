# R59434 historical SPY replay

Run with Python 3.13 from this directory in PowerShell:

```powershell
Get-Content .\spy_history.jsonl | python .\r59434_historical.py
```

Each input line must contain a timezone-aware minute start timestamp, open, high, low, close, volume, and `"complete": true`. Supply SPY IEX regular-session bars in order, 390 per full session or 210 for an early close with the final bar marked `"session_close": true`. The replay emits one JSON event per session. Rejected input exits with status 2.

The strategy checks the distance from a rolling 30-close exponential average at five-minute boundaries. It follows a deviation of at least 24 basis points, simulates entry at the second subsequent minute's open, and exits 178 minutes after entry. It allows one trade per session and charges 5 and 10 basis points per simulated fill in separate scenarios.

The replay matched all eight saved development trades, with +7.52% at 5 bps and +6.72% at 10 bps per fill. These are cumulative simulated P&L divided by fixed trade notional, from 44 reused development sessions after extensive parameter search. The +7.5% target at 10 bps was missed. This entry point reads historical input locally and has no broker or order interface.

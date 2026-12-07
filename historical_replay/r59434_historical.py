"""R59434 historical SPY replay. Read completed JSONL bars from stdin."""
import sys

from continuous_intraday_runner import main


if __name__ == "__main__":
    raise SystemExit(main(["--historical-replay", "r59434", *sys.argv[1:]]))

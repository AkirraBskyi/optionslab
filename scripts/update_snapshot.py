"""Download SPY/VIX history and refresh the bundled snapshot CSV."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from optionslab.data import SNAPSHOT_PATH, clean_history, fetch_yfinance  # noqa: E402


def main() -> None:
    df = clean_history(fetch_yfinance("2005-01-01", pd.Timestamp.today().normalize()))
    df[["spy_close", "vix_close"]] = df[["spy_close", "vix_close"]].round(4)
    SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(SNAPSHOT_PATH, index=False, date_format="%Y-%m-%d")
    print(f"{len(df)} rows, {df['date'].iloc[0]:%Y-%m-%d} to {df['date'].iloc[-1]:%Y-%m-%d}")


if __name__ == "__main__":
    main()

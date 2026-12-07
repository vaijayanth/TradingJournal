"""Special-session bars (Muhurat etc.) that Yahoo and the backtester drop but TradingView and Zerodha keep.

`merge(df, symbol)` inserts every stored special session that is missing from a Yahoo daily DataFrame (columns Open, High, Low,
Close[, Volume], DatetimeIndex) so the Supertrend / ATR recompute sees the same bars as the reference chart. Data:
market-data/special_sessions.json (written by scripts/fetch_special_session.py from NSE's bhavcopy). Idempotent: a date that Yahoo
already has is left alone. Own copy per broker (AZ / ND share no code); the data file is shared market data like iv_history.json.
"""
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent.parent / "market-data" / "special_sessions.json"
_CACHE = {}


def sessions():
    if "d" not in _CACHE:
        try:
            _CACHE["d"] = json.loads(PATH.read_text())
        except Exception:                      # no file = nothing to insert
            _CACHE["d"] = {}
    return _CACHE["d"]


def dates():
    return sorted(sessions())


def merge(df, symbol):
    """Return df with the special-session bars of `symbol` added (dates after df's first bar and not after its last)."""
    import pandas as pd
    sym = symbol[:-3] if symbol.endswith((".NS", ".BO")) else symbol
    if df is None or len(df) == 0:
        return df
    add = []
    for d, s in sessions().items():
        bar = (s.get("bars") or {}).get(sym)
        ts = pd.Timestamp(d)
        if not bar or ts in df.index or ts < df.index[0] or ts > df.index[-1]:
            continue
        add.append((ts, bar))
    if not add:
        return df
    cols = [c for c in ("Open", "High", "Low", "Close", "Volume") if c in df.columns]
    rows = pd.DataFrame([dict(zip(("Open", "High", "Low", "Close", "Volume"), b)) for _, b in add], index=[t for t, _ in add])[cols]
    out = pd.concat([df[cols], rows]).sort_index()
    return out

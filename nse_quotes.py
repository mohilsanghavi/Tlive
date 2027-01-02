#!/usr/bin/env python3
"""Builds nse/nse_quotes.json from NSE's public end-of-day files (no login, no API cookies):
   - sec_bhavdata_full_DDMMYYYY.csv  : every listed security, close and previous close
   - ind_close_all_DDMMYYYY.csv      : every NSE index, close and change
The latest trading day gives Close / Day %; the same files 7, 30 and 365 days earlier give Week / Month / Year %.
Changes are plain price changes (not adjusted for splits / bonus)."""
import csv, io, json, os, sys, datetime as dt, urllib.request, urllib.error, time

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36", "Accept": "*/*", "Referer": "https://www.nseindia.com/"}
BHAV = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_%s.csv"
IDX = "https://nsearchives.nseindia.com/content/indices/ind_close_all_%s.csv"
SERIES = {"EQ", "BE", "BL", "BT", "IL", "IQ"}

def get(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (403, 404): return None
        except Exception:
            pass
        time.sleep(2 * (i + 1))
    return None

def num(v):
    try:
        v = str(v).strip().replace(",", "")
        return float(v) if v not in ("", "-") else None
    except Exception:
        return None

def parse_bhav(text):
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        r = {(k or "").strip().upper(): (v or "").strip() for k, v in r.items()}
        sym, ser = r.get("SYMBOL"), r.get("SERIES")
        if not sym or ser not in SERIES: continue
        close, prev = num(r.get("CLOSE_PRICE")), num(r.get("PREV_CLOSE"))
        if close is None or close <= 0: continue
        if sym in out and ser != "EQ": continue
        out[sym] = (close, prev)
    return out

def parse_idx(text):
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        r = {(k or "").strip().upper(): (v or "").strip() for k, v in r.items()}
        name = (r.get("INDEX NAME") or "").upper()
        close = num(r.get("CLOSING INDEX VALUE"))
        if not name or close is None: continue
        out[name] = (close, None if num(r.get("POINTS CHANGE")) is None else close - num(r.get("POINTS CHANGE")))
    return out

def find(fn, url, d0, back=7):
    """latest available file on or before d0 (skips weekends / holidays)"""
    for i in range(back + 1):
        d = d0 - dt.timedelta(days=i)
        if d.weekday() >= 5: continue
        t = get(url % d.strftime("%d%m%Y"))
        if t:
            data = fn(t)
            if data: return d, data
    return None, {}

def pct(a, b):
    return None if (a is None or b in (None, 0)) else round((a / b - 1) * 100, 2)

def main(out_path, today=None):
    today = today or (dt.datetime.utcnow() + dt.timedelta(hours=5, minutes=30)).date()
    d0, cur = find(parse_bhav, BHAV, today, 10)
    if not cur: sys.exit("no NSE bhavcopy found for the last 10 days")
    i0, icur = find(parse_idx, IDX, d0, 3)
    hist = {}
    for key, days in (("w", 7), ("m", 30), ("y", 365)):
        hist[key] = (find(parse_bhav, BHAV, d0 - dt.timedelta(days=days), 7)[1], find(parse_idx, IDX, d0 - dt.timedelta(days=days), 7)[1])
    q = {}
    for sym, (close, prev) in cur.items():
        g = lambda k: (hist[k][0].get(sym) or (None,))[0]
        q[sym] = [close, prev, pct(close, prev), pct(close, g("m")), None, None, pct(close, g("w")), pct(close, g("y"))]
    ix = {}
    for name, (close, prev) in icur.items():
        g = lambda k: (hist[k][1].get(name) or (None,))[0]
        ix[name] = [close, prev, pct(close, prev), pct(close, g("w")), pct(close, g("m")), pct(close, g("y"))]
    res = {"source": "NSE end-of-day files (bhavcopy)", "stockStamp": d0.strftime("%d-%b-%Y") + " close", "indexStamp": (i0 or d0).strftime("%d-%b-%Y") + " close",
           "fetched": dt.datetime.utcnow().isoformat() + "Z", "cols": ["ltp", "prevClose", "dayPct", "pct30d", "hi52", "lo52", "wkPct", "yrPct"], "q": q, "idx": ix}
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    json.dump(res, open(out_path, "w"), separators=(",", ":"))
    print("stocks", len(q), "indices", len(ix), "close date", d0)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "nse/nse_quotes.json")

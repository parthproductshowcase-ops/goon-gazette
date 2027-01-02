"""The Fifty: this season's top players, valued the way THIS league plays.

    write(d) -> dict          # d is the dict build.py / web_current.py make (needs d["days"])
    python -m pipeline.top50  # rebuild from the web archive and print the top 15

Every rostered player's season totals so far are z-scored per category across the whole
rostered pool (the Last Night Scorer: volume-aware % impact, turnovers count against) and
summed, then put on a 0 to 100 scale (100 = the most valuable player in the league).
Nothing here says which categories a manager has given up (Parth, Jan 2): the site and its
public data files must not print anyone's strategy.

Writes docs/data/top50.json. Never blocks the paper (callers wrap it in try/except).
"""
import json
from pathlib import Path

from .players import Scorer, _add_line, _empty, _line, pct_map

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache" / "days"
OUT = ROOT / "docs" / "data" / "top50.json"
MIN_GAMES = 5      # players with fewer games are listed but not ranked


def season_days(d):
    """Every cached day of the season (cache/days) plus whatever the build loaded.
    d["days"] alone is only last week and this week, which made "season" values an 11-day sample."""
    days = {}
    if not d.get("sample"):
        for f in sorted(CACHE.glob("20??-??-??.json")):
            if f.stem <= d["date"]:
                try:
                    days[f.stem] = json.loads(f.read_text())
                except ValueError as e:
                    print("top50: unreadable day", f.name, e)
    days.update(d.get("days") or {})
    return days


def _agg_players(d):
    """Season totals per player over every day he sat on a league roster, bench included.
    He belongs to whoever has him on the latest day; players nobody has now are left out."""
    cats, pmap = d["cats"], pct_map(d["cats"], d.get("frac") or {})
    days, P, owner = season_days(d), {}, {}
    for dt in sorted(days):
        today = {}
        for tk, lines in days[dt].items():
            for ln in lines:
                k = ln.get("pk") or ln["name"]
                today[k] = tk
                p = P.setdefault(k, {**_empty(), "name": ln["name"], "nba": ln.get("nba", "")})
                if _add_line(p, ln["stats"], cats, pmap):
                    p["games"] += 1
                    p["nba"] = ln.get("nba") or p["nba"]
        if today:
            owner = today
    for k, tk in owner.items():
        P[k]["team"] = tk
    return [p for k, p in P.items() if k in owner and p["games"] > 0]


def rank(rows):
    """Score 0 to 100, best categories and rank, in place."""
    ranked = [r["full_z"] for r in rows if r["games"] >= MIN_GAMES] or [0, 1]
    lo, hi = min(ranked), max(ranked)
    for r in rows:
        z = r["z"]
        r["score"] = round(max(0.0, min(100.0, (r["full_z"] - lo) / ((hi - lo) or 1) * 100)), 1)
        r["best"] = [cid for cid in sorted(z, key=z.get, reverse=True) if z[cid] > 0.4][:3]
    rows.sort(key=lambda r: (-(r["games"] >= MIN_GAMES), -r["score"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1 if r["games"] >= MIN_GAMES else None


def build(d):
    cats = d["cats"]
    players = _agg_players(d)
    if not players:
        return None
    scorer = Scorer(players, cats)
    rows = []
    for p in players:
        z = scorer.z(p)
        rows.append({"name": p["name"], "team": p["team"], "nba": p["nba"], "games": p["games"],
                     "full_z": round(sum(z.values()), 2), "z": {k: round(v, 2) for k, v in z.items()}, "line": _line(p, cats)})
    rank(rows)
    return {"date": d["date"], "week": d["league"].get("current_week"), "cats": cats,
            "team_names": {tk: {"name": v["name"], "manager": v.get("manager", "")} for tk, v in d["teams"].items()},
            "players": rows[:50], "rest": rows[50:], "pool": len(rows), "min_games": MIN_GAMES,
            "from": min(season_days(d)), "value_cats": sorted({c for r in rows for c in r["z"]})}


def write(d):
    t = build(d)
    if not t:
        print("top50 skipped: no player lines yet")
        return None
    OUT.write_text(json.dumps(t, indent=1, ensure_ascii=False))
    print("wrote", OUT, "top:", ", ".join(f"{r['name']} {r['score']}" for r in t["players"][:3]))
    return t


if __name__ == "__main__":
    from .web_current import build_d, SRC
    d = build_d(json.loads(SRC.read_text()))
    t = write(d)
    if t:
        nm = lambda tk: t["team_names"][tk]["name"]
        for r in t["players"][:15]:
            print(f"  {r['rank']:>2} {r['name']:<26} {nm(r['team']):<22} {r['score']:>5} {r['games']} gp")

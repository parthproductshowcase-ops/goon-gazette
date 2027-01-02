"""Category-league analytics. Pure Python, no Yahoo knowledge.

Input `d` (internal format):
  league   {name, season, current_week, ...}
  cats     [{id, name, hb (higher is better), pct}]
  teams    {tk: {name, manager, logo}}
  standings{tk: {rank, w, l, t}}        # category W-L-T, as Yahoo H2H cats reports it
  weekly   {week: {tk: {cat: val}}}     # completed weeks only
  matchups [{week, a, b, a_stats, b_stats}]   # current week, live
  season   {tk: {cat: val}}
  daily    {tk: {cat: val}}             # yesterday
  bench    {tk: [{player, stats}]}      # yesterday's benched producers
  date     'YYYY-MM-DD' (the day being recapped)
"""
import re
from statistics import mean, pstdev


def _z(vals, hb):
    clean = [v for v in vals.values() if v is not None]
    if len(clean) < 2:
        return {t: 0.0 for t in vals}
    mu, sd = mean(clean), pstdev(clean)
    if sd == 0:
        return {t: 0.0 for t in vals}
    sign = 1 if hb else -1
    return {t: (sign * (v - mu) / sd if v is not None else 0.0) for t, v in vals.items()}


def zscores(table, cats, teams):
    return {c["id"]: _z({t: (table.get(t) or {}).get(c["id"]) for t in teams}, c["hb"]) for c in cats}


def cmp_cat(a, b, hb, pct=False):
    """1 if a wins the category, -1 if b, 0 tie/unknown."""
    if a is None or b is None:
        return 0
    if abs(a - b) < (1e-4 if pct else 1e-9):
        return 0
    return (1 if a > b else -1) * (1 if hb else -1)


def is_swing(a, b, c):
    if a is None or b is None:
        return False
    diff = abs(a - b)
    if c["pct"]:
        return diff <= 0.015
    big = max(abs(a), abs(b), 1)
    return diff <= 2 or diff / big <= 0.06


def _pct(w, l, t):
    g = w + l + t
    return (w + 0.5 * t) / g if g else None


def team_id(key):
    """The team number N from any team key: web.l.39751.t.N, 466.l.39751.t.N or plain N."""
    return str(key).rsplit(".t.", 1)[-1]


def league_id(key):
    """The league id from a team key, or None for a plain number."""
    m = re.search(r"\.l\.(\d+)\.t\.", str(key))
    return m.group(1) if m else None


def rekey_prev(prev, d):
    """Map a history snapshot's team keys onto today's keys by team number, so power moves
    and odds moves survive the switch from web.l.<id>.t.N to <game>.l.<id>.t.N.
    A snapshot from a different league (the sample) is dropped."""
    if not prev or not prev.get("teams"):
        return prev
    cur = {team_id(k): k for k in d["teams"]}
    old = next(iter(prev["teams"]))
    if league_id(old) != league_id(next(iter(d["teams"]))):
        return None
    out = dict(prev)
    out["power"] = [dict(p, team=cur.get(team_id(p["team"]), p["team"])) for p in prev.get("power", [])]
    if prev.get("race") and prev["race"].get("rows"):
        out["race"] = dict(prev["race"], rows=[dict(r, team=cur.get(team_id(r["team"]), r["team"]))
                                                for r in prev["race"]["rows"]])
    return out


def teams_beaten(weekly, cats, teams):
    """[wins, losses, ties] for every team against all the others, one matchup per opponent per week
    (the Gauntlet's count), plus each team's share of all those categories as the tie-break."""
    rec, share = {t: [0, 0, 0] for t in teams}, {t: [0.0, 0] for t in teams}
    for wk in weekly:
        for t in teams:
            for o in teams:
                if o == t:
                    continue
                r = [cmp_cat((wk.get(t) or {}).get(c["id"]), (wk.get(o) or {}).get(c["id"]), c["hb"], c["pct"]) for c in cats]
                m = sum(r)
                rec[t][0 if m > 0 else 1 if m < 0 else 2] += 1
                share[t][0] += m
                share[t][1] += len(r)
    key = lambda t: (-(_pct(*rec[t]) or 0), -(share[t][0] / share[t][1] if share[t][1] else 0))
    return rec, sorted(teams, key=key)


def rank_power(rows, weekly, cats):
    """Power rank = season record if every team played every team each completed week (Parth, Jan 2).
    Moves are against the same ranking one week earlier. rows keep "score", the old z-score blend,
    because the projections read it as season strength. Before week 1 ends, rank on that score."""
    teams = [r["team"] for r in rows]
    rows.sort(key=lambda r: -r["score"])
    was = {}
    if weekly:
        rec, order = teams_beaten(weekly, cats, teams)
        pos = {t: i for i, t in enumerate(order)}
        rows.sort(key=lambda r: pos[r["team"]])
        for r in rows:
            r["beaten"] = rec[r["team"]]
        if len(weekly) > 1:
            was = {t: i for i, t in enumerate(teams_beaten(weekly[:-1], cats, teams)[1], 1)}
    for i, r in enumerate(rows, 1):
        r["rank"], r["move"] = i, was.get(r["team"], i) - i
    return rows


def power_rankings(d, prev):
    teams, cats = list(d["teams"]), d["cats"]
    zs = zscores(d["season"], cats, teams)
    weeks = sorted(d["weekly"])
    zr = zscores(d["weekly"][weeks[-1]], cats, teams) if weeks else zs
    rows = []
    for t in teams:
        s = sum(zs[c["id"]][t] for c in cats)
        r = sum(zr[c["id"]][t] for c in cats)
        rows.append({
            "team": t, "score": round(0.7 * s + 0.3 * r, 2), "season_z": round(s, 2),
            "recent_z": round(r, 2),
            "cat_z": {c["id"]: round(zs[c["id"]][t], 2) for c in cats},
        })
    rank_power(rows, [d["weekly"][w] for w in weeks], cats)
    for row in rows:
        z = row["cat_z"]
        row["best_cat"] = max(z, key=z.get) if z else None
        row["worst_cat"] = min(z, key=z.get) if z else None
    return rows, zs


def all_play(d):
    """Every team vs every team, every completed week, category by category."""
    cats, teams = d["cats"], list(d["teams"])
    rec = {t: [0, 0, 0] for t in teams}
    for wk in d["weekly"].values():
        for t in teams:
            for o in teams:
                if o == t:
                    continue
                for c in cats:
                    r = cmp_cat((wk.get(t) or {}).get(c["id"]), (wk.get(o) or {}).get(c["id"]),
                                c["hb"], c["pct"])
                    rec[t][0 if r > 0 else 1 if r < 0 else 2] += 1
    return rec


def luck(d):
    ap = all_play(d)
    rows = []
    for t in d["teams"]:
        s = d["standings"].get(t, {})
        actual = _pct(s.get("w", 0), s.get("l", 0), s.get("t", 0))
        exp = _pct(*ap[t])
        if actual is None or exp is None:
            continue
        rows.append({"team": t, "actual": round(actual, 3), "expected": round(exp, 3),
                     "luck": round(actual - exp, 3)})
    rows.sort(key=lambda x: -x["luck"])
    return rows


def matchup_board(d):
    out = []
    for m in d["matchups"]:
        rows, score = [], [0, 0, 0]
        for c in d["cats"]:
            a, b = m["a_stats"].get(c["id"]), m["b_stats"].get(c["id"])
            r = cmp_cat(a, b, c["hb"], c["pct"])
            score[0 if r > 0 else 1 if r < 0 else 2] += 1
            rows.append({"cat": c["id"], "a": a, "b": b,
                         "lead": "a" if r > 0 else "b" if r < 0 else "tie",
                         "swing": is_swing(a, b, c)})
        out.append({"a": m["a"], "b": m["b"], "score": score, "cats": rows,
                    "swings": sum(1 for x in rows if x["swing"])})
    out.sort(key=lambda m: -m["swings"])
    return out


def daily_report(d):
    daily = d.get("daily") or {}
    teams = [t for t in d["teams"] if daily.get(t)]
    if len(teams) < 2:
        return None
    zs = zscores(daily, d["cats"], teams)
    tot = {t: sum(zs[c["id"]][t] for c in d["cats"]) for t in teams}
    order = sorted(teams, key=lambda t: -tot[t])
    leaders = {}
    for c in d["cats"]:
        vals = [(t, daily[t].get(c["id"])) for t in teams if daily[t].get(c["id"]) is not None]
        if vals:
            best = max(vals, key=lambda x: x[1] if c["hb"] else -x[1])
            leaders[c["id"]] = {"team": best[0], "value": best[1]}
    return {"best": order[0], "worst": order[-1], "z": {t: round(tot[t], 2) for t in teams},
            "leaders": leaders}


def bench_report(d):
    counting = [c for c in d["cats"] if c["hb"] and not c["pct"]]
    pts = next((c["id"] for c in counting if c["name"].upper() in ("PTS", "POINTS")), None)
    rows = []
    for t, players in (d.get("bench") or {}).items():
        if not players:
            continue
        wasted = sum((p["stats"].get(pts) or 0) for p in players) if pts else 0
        top = max(players, key=lambda p: (p["stats"].get(pts) or 0) if pts else 0)
        rows.append({"team": t, "players": len(players), "wasted_pts": wasted,
                     "top_player": top["player"], "top_pts": top["stats"].get(pts) if pts else None})
    rows.sort(key=lambda r: (-r["wasted_pts"], -r["players"]))
    return rows


def analyze(d, prev=None):
    prev = rekey_prev(prev, d)
    power, zs = power_rankings(d, prev)
    lk = {r["team"]: r["luck"] for r in luck(d)}
    for p in power:
        p["luck"] = lk.get(p["team"])
    from .players import weekly_report
    return {
        "players": weekly_report(d) if d.get("days") else {},
        "race": race(d, prev) if d.get("schedule") else None,
        "last_week": last_week(d, {p["team"]: p["rank"] for p in power}),
        "trends": trends(d),
        "league": d["league"], "date": d.get("date"), "sample": d.get("sample", False),
        "cats": d["cats"], "teams": d["teams"], "standings": d["standings"],
        "power": power, "luck": luck(d),
        "matchups": matchup_board(d), "daily": daily_report(d), "bench": bench_report(d),
        "weeks_played": len(d["weekly"]),
        "gauntlet": gauntlet(d),
        "race_inputs": race_inputs(d) if d.get("schedule") else None,
    }


def race_inputs(d):
    """What race() needs besides tonight's scoreboard, so the Tonight run can redo the odds after the last game
    without refetching the season (today.py reads this from league.json)."""
    return {"week": d["league"]["current_week"], "teams": list(d["teams"]), "strength": _cat_strength(d),
            "schedule": {str(w): ms for w, ms in (d.get("schedule") or {}).items()},
            "standings": {t: {k: d["standings"][t].get(k) for k in ("w", "l", "t", "rank")} for t in d["teams"]},
            "num_playoff_teams": d.get("num_playoff_teams") or 6, "reg_end": d.get("reg_end")}


# ---------- race to the championship ----------
def _cat_strength(d):
    """Per team, per category: share of all-play category matchups won, regressed to .5 early."""
    teams, cats, weeks = list(d["teams"]), d["cats"], d["weekly"]
    n, k = len(weeks), 2
    out = {}
    for t in teams:
        out[t] = {}
        for c in cats:
            w = g = 0
            for wk in weeks.values():
                for o in teams:
                    if o == t:
                        continue
                    r = cmp_cat((wk.get(t) or {}).get(c["id"]), (wk.get(o) or {}).get(c["id"]), c["hb"], c["pct"])
                    if r:
                        g += 1
                        w += r > 0
            q = w / g if g else .5
            out[t][c["id"]] = (q * n + .5 * k) / (n + k)
    return out


def _log5(a, b):
    a, b = min(max(a, .05), .95), min(max(b, .05), .95)
    return a * (1 - b) / (a * (1 - b) + b * (1 - a))


def race(d, prev=None, sims=2000, seed=42, strength=None):
    import random
    rnd = random.Random(seed)
    teams, cats = list(d["teams"]), d["cats"]
    npo = d.get("num_playoff_teams") or 6
    strength = strength or _cat_strength(d)
    cur = d["league"]["current_week"]
    sched = {int(w): ms for w, ms in (d.get("schedule") or {}).items()}
    live = {(m["a"], m["b"]): m for m in d.get("matchups", [])}
    f = d.get("week_progress", 0)
    # per matchup, per category win probability for side a
    plan = []
    for w in sorted(sched):
        for a, b in sched[w]:
            probs = []
            for c in cats:
                p = _log5(strength[a][c["id"]], strength[b][c["id"]])
                m = live.get((a, b)) if w == cur else None
                if m:  # blend in the live lead as the week goes on
                    r = cmp_cat(m["a_stats"].get(c["id"]), m["b_stats"].get(c["id"]), c["hb"], c["pct"])
                    p = (1 - f) * p + f * (1 if r > 0 else 0 if r < 0 else .5)
                probs.append(p)
            plan.append((a, b, probs))
    base = {t: [d["standings"][t]["w"], d["standings"][t]["l"], d["standings"][t]["t"]] for t in teams}
    po = {t: 0 for t in teams}
    top = {t: 0 for t in teams}
    wins = {t: 0.0 for t in teams}
    for _ in range(sims):
        rec = {t: base[t][:] for t in teams}
        for a, b, probs in plan:
            for p in probs:
                if rnd.random() < p:
                    rec[a][0] += 1; rec[b][1] += 1
                else:
                    rec[b][0] += 1; rec[a][1] += 1
        order = sorted(teams, key=lambda t: (-(rec[t][0] + .5 * rec[t][2]) / max(1, sum(rec[t])), rnd.random()))
        for i, t in enumerate(order):
            po[t] += i < npo
            top[t] += i == 0
            wins[t] += rec[t][0]
    prev_odds = {r["team"]: r["playoff_odds"] for r in (prev or {}).get("race", {}).get("rows", [])}
    by_rank = sorted(teams, key=lambda t: d["standings"][t].get("rank") or 99)
    lead = d["standings"][by_rank[0]]
    line = d["standings"][by_rank[npo - 1]] if len(by_rank) >= npo else lead
    rows = []
    for t in by_rank:
        s = d["standings"][t]
        odds = po[t] / sims
        rows.append({
            "team": t, "rank": s.get("rank"), "w": s["w"], "l": s["l"], "t": s["t"],
            "back": ((lead["w"] - s["w"]) + (s["l"] - lead["l"])) / 2,
            "vs_line": ((line["w"] - s["w"]) + (s["l"] - line["l"])) / 2,
            "playoff_odds": round(odds, 3), "top_seed_odds": round(top[t] / sims, 3),
            "proj_w": round(wins[t] / sims), "odds_move": round(odds - prev_odds[t], 3) if t in prev_odds else None,
        })
    # coarse: too few weeks played to show odds to the percent; pages round to the nearest 5 until week 8
    return {"rows": rows, "playoff_teams": npo, "weeks_left": len(sched), "reg_end": d.get("reg_end"),
            "sims": sims, "week": cur, "coarse": (cur or 0) < 8}


# ---------- the gauntlet: every team against every team, every week ----------
def gauntlet_live(matchups, cats, week, through):
    """The Gauntlet's live week from a scoreboard (raw a_stats/b_stats), for the Tonight runs."""
    g = gauntlet({"cats": cats, "weekly": {}, "league": {"current_week": week}, "matchups": matchups, "date": through})
    return g["weeks"][-1] if g else None


def gauntlet(d):
    """Category lines per team for each finished week plus the live one, with real opponents.
    The page (index.html#gauntlet) plays every pair off with the same rules as cmp_cat."""
    cats = d["cats"]

    def lines(tbl):
        out = {}
        for t, row in (tbl or {}).items():
            if not row:
                continue
            out[t] = {c["id"]: (None if row.get(c["id"]) is None else round(row[c["id"]], 5 if c["pct"] else 2))
                      for c in cats}
        return out

    def opps(ms):
        o = {}
        for m in ms or []:
            o[m["a"]], o[m["b"]] = m["b"], m["a"]
        return o

    weeks = []
    for w in sorted(d["weekly"]):
        weeks.append({"week": w, "live": False, "lines": lines(d["weekly"][w]),
                      "opp": opps((d.get("results") or {}).get(w))})
    cur = (d.get("league") or {}).get("current_week")
    if d.get("matchups") and cur not in d["weekly"]:
        tbl = {}
        for m in d["matchups"]:
            tbl[m["a"]], tbl[m["b"]] = m["a_stats"], m["b_stats"]
        played = any(v for row in tbl.values() for c in cats if not c["pct"] and c["hb"]
                     for v in [(row or {}).get(c["id"])] if v)
        if played:  # a fresh week with no games yet stays off; the page shows last week's final
            weeks.append({"week": cur, "live": True, "through": d.get("date"), "lines": lines(tbl),
                          "opp": opps(d["matchups"])})
    weeks = [w for w in weeks if len(w["lines"]) >= 2]
    return {"weeks": weeks} if weeks else None


# ---------- last week ----------
def last_week(d, power_rank):
    if not d["weekly"]:
        return None
    lw = max(d["weekly"])
    cats, wk = d["cats"], d["weekly"][lw]
    teams = [t for t in d["teams"] if t in wk]
    ap = {}
    for t in teams:
        beat = 0
        for o in teams:
            if o == t:
                continue
            sc = sum(cmp_cat(wk[t].get(c["id"]), wk[o].get(c["id"]), c["hb"], c["pct"]) for c in cats)
            beat += sc > 0
        ap[t] = beat
    games = []
    for m in (d.get("results") or {}).get(lw, []):
        sc = [0, 0, 0]
        for c in cats:
            r = cmp_cat(m["a_stats"].get(c["id"]), m["b_stats"].get(c["id"]), c["hb"], c["pct"])
            sc[0 if r > 0 else 1 if r < 0 else 2] += 1
        win = m["a"] if sc[0] > sc[1] else m["b"] if sc[1] > sc[0] else None
        games.append({"a": m["a"], "b": m["b"], "score": sc, "winner": win})
    upset = None
    for g in games:
        if not g["winner"]:
            continue
        loser = g["b"] if g["winner"] == g["a"] else g["a"]
        gap = power_rank.get(g["winner"], 0) - power_rank.get(loser, 0)
        if gap > 0 and (upset is None or gap > upset["gap"]):
            upset = {"winner": g["winner"], "loser": loser, "gap": gap, "score": g["score"]}
    closest = min(games, key=lambda g: abs(g["score"][0] - g["score"][1])) if games else None
    losers = [(g["b"] if g["winner"] == g["a"] else g["a"]) for g in games if g["winner"]]
    robbed = max(losers, key=lambda t: ap.get(t, 0)) if losers else None
    leaders = {}
    for c in cats:
        vals = [(t, wk[t].get(c["id"])) for t in teams if wk[t].get(c["id"]) is not None]
        if vals:
            b = max(vals, key=lambda x: x[1] if c["hb"] else -x[1])
            leaders[c["id"]] = {"team": b[0], "value": b[1]}
    order = sorted(teams, key=lambda t: -ap[t])
    return {"week": lw, "games": games, "allplay": ap, "opponents": len(teams) - 1,
            "mvp": order[0], "dud": order[-1], "upset": upset, "closest": closest,
            "robbed": robbed if robbed and ap.get(robbed, 0) >= (len(teams) - 1) / 2 else None,
            "leaders": leaders}


# ---------- trends ----------
def trends(d):
    weeks = sorted(d["weekly"])
    if len(weeks) < 2:
        return None
    teams, cats = list(d["teams"]), d["cats"]
    rank_by_week = {t: [] for t in teams}
    for i in range(len(weeks)):
        cum = {}
        for t in teams:
            cum[t] = {}
            for c in cats:
                vals = [d["weekly"][w].get(t, {}).get(c["id"]) for w in weeks[:i + 1]]
                vals = [v for v in vals if v is not None]
                cum[t][c["id"]] = (sum(vals) / len(vals) if c["pct"] else sum(vals)) if vals else None
        zs = zscores(cum, cats, teams)
        order = sorted(teams, key=lambda t: -sum(zs[c["id"]][t] for c in cats))
        for r, t in enumerate(order, 1):
            rank_by_week[t].append(r)
    ap_by_week = {t: [] for t in teams}
    for w in weeks:
        wk = d["weekly"][w]
        for t in teams:
            win = g = 0
            for o in teams:
                if o == t:
                    continue
                for c in cats:
                    r = cmp_cat(wk.get(t, {}).get(c["id"]), wk.get(o, {}).get(c["id"]), c["hb"], c["pct"])
                    if r:
                        g += 1
                        win += r > 0
            ap_by_week[t].append(round(win / g, 3) if g else None)
    form = []
    for t in teams:
        s = [x for x in ap_by_week[t] if x is not None]
        if not s:
            continue
        recent = s[-3:]
        form.append({"team": t, "season": round(mean(s), 3), "recent": round(mean(recent), 3),
                     "delta": round(mean(recent) - mean(s), 3),
                     "rank_change": rank_by_week[t][0] - rank_by_week[t][-1]})
    form.sort(key=lambda r: -r["delta"])
    return {"weeks": weeks, "rank_by_week": rank_by_week, "allplay_by_week": ap_by_week, "form": form}

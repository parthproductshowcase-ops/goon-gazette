"""Projected finish: the final score and winner of every matchup this week.

    python -m pipeline.project            # write docs/data/proj.json (after the wire data step)
    project.live(d, games)                # the same, from a Tonight run, with tonight's games part played

One engine, every team treated the same. What is already banked (the official week totals) plus every
game left: NBA schedule x chance to play (ESPN injury report) x a legal Yahoo lineup each day x how
reliably that manager fills it. A player's games are resampled from his own last 20, scaled to his
expected minutes and recent per-minute rates, so hot nights, duds and PTS-with-TO swings stay real.
4,000 finishes per matchup give the average category score and each side's chance to win.

Inputs are committed files only (cache/wire, cache/days, docs/data/league.json); no Yahoo or Claude calls.
Publishes the score, the winner and the odds. Nothing per category: that stays between a manager and his panic.
"""
import json
import re
import sys
import unicodedata
import zlib
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ET = ZoneInfo("America/New_York")
SIMS = 4000
KEYS = ["fgm", "fga", "ftm", "fta", "tpm", "tpa", "pts", "oreb", "dreb", "ast", "stl", "blk", "to"]
KI = {k: i for i, k in enumerate(KEYS)}
CNT = {"10": "tpm", "12": "pts", "13": "oreb", "14": "dreb", "16": "ast", "17": "stl", "18": "blk", "19": "to"}
PCT = {"5": ("fgm", "fga"), "8": ("ftm", "fta"), "11": ("tpm", "tpa")}
OUT_SLOTS = {"BN", "IL", "IL+", "IR", "NA", None, ""}
ABBR = {"GS": "GSW", "NY": "NYK", "SA": "SAS", "NO": "NOP", "UTAH": "UTA", "WSH": "WAS", "PHO": "PHX"}
GRP = {"PG": "G", "SG": "G", "G": "G", "SF": "F", "PF": "F", "F": "F", "C": "C"}
SLOTS = {"PG": 1, "SG": 1, "G": 1, "SF": 1, "PF": 1, "F": 1, "C": 2, "Util": 2}
# prior minutes pulling a noisy per-minute rate toward his position group's rotation players
K_RATE = {"stl": 300, "blk": 300, "oreb": 200, "dreb": 120, "ast": 120, "to": 150, "tpa": 120, "fga": 80, "fta": 120}
NOISE_P, NOISE_S = 0.20, 0.30  # how wrong a projection can be, per player and per stat
# season strength (the paper's power score) gets half the say on day one and fades out as real stats land.
# Slopes fitted on weeks 2 to 9 (47 matchups): a 10-point power gap is about 3 categories and a 77% favorite.
PRIOR, PRIOR_ODDS, PRIOR_CATS = 0.5, 0.12, 0.29


def norm(t):
    return ABBR.get((t or "").upper(), (t or "").upper())


def key(n):
    n = unicodedata.normalize("NFKD", n or "").encode("ascii", "ignore").decode().lower()
    return " ".join(w for w in re.sub(r"[^a-z ]", "", n).split() if w not in ("jr", "sr", "ii", "iii", "iv"))


def load(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return default


class World:
    """Everything known at one moment: box scores, rosters, injuries and the schedule."""

    def __init__(self, root, today):
        w = Path(root) / "cache" / "wire"
        self.today = today
        sch = load(w / "schedule.json", {}) or {}
        self.sched, self.tips = sch.get("games", {}), sch.get("tips") or {}
        self.rosters = (load(w / "rosters.json", {}) or {}).get("teams", {})
        lg = load(w / "league.json", {}) or {}
        self.weeks = lg.get("weeks") or {}
        self.slots = [s for s, n in (lg.get("slots") or SLOTS).items() if s not in ("BN", "IL", "IL+") for _ in range(n)]
        self.inj = {key(i["name"]): i for i in (load(w / "injuries.json", {}) or {}).get("injuries", [])}
        self.box = defaultdict(list)
        for f in sorted((w / "box").glob("20??-??-??.json")):
            if f.stem >= today.isoformat():
                continue
            for p in (load(f, {}) or {}).get("players", []):
                if p.get("min") and not p.get("dnp"):
                    self.box[key(p["name"])].append({**p, "date": f.stem})
        self.days = {f.stem: load(f, {}) for f in sorted((Path(root) / "cache" / "days").glob("20??-??-??.json")) if f.stem < today.isoformat()}
        self.lg = self._league_rates()
        self._st = {}

    def _league_rates(self):
        t, g = defaultdict(float), defaultdict(lambda: defaultdict(float))
        for gs in self.box.values():
            for x in gs:
                if x["min"] >= 20:
                    for s in KEYS + ["min"]:
                        t[s] += x.get(s, 0)
                        g[GRP.get((x.get("pos") or "F").upper(), "F")][s] += x.get(s, 0)
        d = lambda a, b, z: t[a] / t[b] if t[b] else z
        return {"fg": d("fgm", "fga", .47), "ft": d("ftm", "fta", .79), "tp": d("tpm", "tpa", .36),
                "grp": {p: {s: v[s] / v["min"] for s in KEYS} for p, v in g.items() if v["min"]}}

    def state(self, name):
        """Expected line, lineup value and resampling logs for one player, or None with under 3 games on file."""
        k = key(name)
        if k in self._st:
            return self._st[k]
        gs = self.box.get(k, [])
        st = None
        if len(gs) >= 3:
            def tot(sub):
                t = {s: float(sum(x.get(s, 0) for x in sub)) for s in KEYS}
                t["min"] = float(sum(x["min"] for x in sub))
                for m, a, r, K in (("fgm", "fga", "fg", 60), ("ftm", "fta", "ft", 20), ("tpm", "tpa", "tp", 30)):
                    if t[a]:
                        t[m] = (t[m] + self.lg[r] * K) / (t[a] + K) * t[a]
                return t
            a10, aA = tot(gs[-10:]), tot(gs)
            rate = {s: .6 * a10[s] / a10["min"] + .4 * aA[s] / aA["min"] for s in KEYS}
            g_ = self.lg["grp"].get(GRP.get((gs[-1].get("pos") or "F").upper(), "F"), {})
            for s, K in K_RATE.items():
                if g_.get(s):
                    rate[s] = (rate[s] * aA["min"] + g_[s] * K) / (aA["min"] + K)
            mins = .5 * mean(x["min"] for x in gs[-3:]) + .5 * mean(x["min"] for x in gs[-10:])
            e = {s: rate[s] * mins for s in KEYS}
            e["tpm"] = min(e["tpm"], e["fgm"])
            e["pts"] = 2 * (e["fgm"] - e["tpm"]) + 3 * e["tpm"] + e["ftm"]
            logs = np.array([[x.get(s, 0) for s in KEYS] for x in gs[-20:]], float)
            lm = logs.mean(0)
            ratio = np.array([e[s] / lm[i] if lm[i] > 0 else 0.0 for i, s in enumerate(KEYS)])
            # lineup value: roughly what an 11-category manager starts first
            val = (e["pts"] / 6 + e["tpm"] / 1.2 + e["oreb"] / 1.2 + e["dreb"] / 2.5 + e["ast"] / 2.5 + e["stl"] / .5 + e["blk"] / .6
                   - e["to"] / 1.1 + (e["fgm"] - self.lg["fg"] * e["fga"]) / .9 + (e["ftm"] - self.lg["ft"] * e["fta"]) / .5)
            st = {"k": k, "team": norm(gs[-1]["team"]), "logs": logs * ratio, "val": val, "last": gs[-1]["date"]}
        self._st[k] = st
        return st

    def avail(self, k, day):
        """Chance he plays on `day`, from the ESPN injury report."""
        i = self.inj.get(k)
        if not i:
            return .97
        s = (i.get("status") or "").lower()
        ahead = (day - self.today).days
        try:
            back = (date.fromisoformat(i["return"][:10]) - day).days if i.get("return") else None
        except ValueError:
            back = None
        if s == "out":
            if back is not None:
                return 0.0 if back > 0 else .7
            gs = self.box.get(k, [])
            cold = not gs or (self.today - date.fromisoformat(gs[-1]["date"])).days > 10
            return 0.0 if cold or ahead < 2 else .4
        if s == "doubtful":
            return .25 if ahead < 2 else .7
        if s in ("day-to-day", "questionable"):
            return .65 if ahead < 2 else .9
        return .85

    def plays(self, team, iso):
        return any(team in (norm(a), norm(h)) for a, h in self.sched.get(iso, []))

    def lineup(self, cands):
        """Best legal lineup: cands [(value, name, eligible)], greedy by value with slot matching."""
        chosen, match = [], {}

        def place(i, seen):
            for j, s in enumerate(self.slots):
                if j not in seen and (s in chosen[i][2] or s == "Util"):
                    seen.add(j)
                    if j not in match or place(match[j], seen):
                        match[j] = i
                        return True
            return False
        for c in sorted(cands, key=lambda c: -c[0]):
            chosen.append(c)
            if not place(len(chosen) - 1, set()):
                chosen.pop()
            if len(chosen) == len(self.slots):
                break
        return [c[1] for c in chosen]

    def habit(self, tk, n=21):
        """Share of playable games this manager really started over the last three weeks."""
        started = possible = 0
        for iso in list(self.days)[-n:]:
            played = [l.get("pos") for l in (self.days[iso] or {}).get(tk, []) if (l.get("stats") or {}).get("9004003") and l.get("pos") not in ("IL", "IL+")]
            started += sum(p != "BN" for p in played)
            possible += min(len(self.slots), len(played))
        return min(1.0, max(.7, started / possible)) if possible else .95


def banked(W, tk, official, start, tonight=None):
    """The week's totals so far as makes and attempts. Official week numbers win; attempts come from daily lines."""
    t = dict.fromkeys(KEYS, 0.0)
    rows = [l for iso, d in W.days.items() if iso >= start for l in (d or {}).get(tk, [])] + list(tonight or [])
    for l in rows:
        s = l.get("stats") or {}
        if l.get("pos") in OUT_SLOTS:
            continue
        for fid, (m, a) in (("9004003", PCT["5"]), ("9007006", PCT["8"])):
            v = s.get(fid)
            if v and v[1]:
                t[m] += v[0] or 0
                t[a] += v[1]
    seen, pts = sum((l.get("stats") or {}).get("12") or 0 for l in rows if l.get("pos") not in OUT_SLOTS), official.get("12") or 0
    if seen and pts:  # a finished night the daily cache doesn't have yet: stretch attempts to match the points
        for a in ("fga", "fta"):
            t[a] *= pts / seen
    for c, k in CNT.items():
        t[k] = float(official.get(c) or 0)
    for c in ("5", "8"):
        m, a = PCT[c]
        if official.get(c) is not None:
            t[m] = official[c] * t[a]
    t["tpa"] = t["tpm"] / official["11"] if official.get("11") else t["tpm"] / .36
    return np.array([t[k] for k in KEYS])


def team_sims(W, tk, base, days, rng, live=None):
    """4,000 finishes for one team: what is banked plus every game left. Returns (sims x stats, expected starts)."""
    tot = np.tile(base, (SIMS, 1))
    roster = (W.rosters.get(tk) or {}).get("players", [])
    habit, starts, form = W.habit(tk), 0.0, {}
    for iso in days:
        day = date.fromisoformat(iso)
        tonight = live is not None and iso == live["date"]
        slots = live["slots"].get(tk, {}) if tonight else {}
        cands, P = [], {}
        for p in roster:
            st = W.state(p["name"])
            team = norm(p.get("nba")) if p.get("nba") else st and st["team"]
            if not st or not W.plays(team, iso):
                continue
            pr = W.avail(st["k"], day)
            if p.get("slot") in ("IL", "IL+") and not tonight:
                pr *= .5  # he has to be activated first
            share = 1.0
            if tonight:
                share = live["left"].get(team, 0.0)  # how much of his game is still to come
                if share < 1 and st["k"] in live["playing"]:
                    pr = 1.0
                elif share < .8:
                    pr = 0.0 if st["k"] not in live["playing"] else 1.0  # a quarter in without a stat: he isn't playing
            if pr <= 0 or share <= 0:
                continue
            P[p["name"]] = (st, pr, share)
            cands.append((st["val"] * pr, p["name"], set(p.get("eligible") or [])))
        if tonight and slots:
            on, h = [n for n in P if slots.get(key(n)) not in OUT_SLOTS], 1.0
        else:
            on, h = W.lineup(cands), habit
        for n in on:
            st, pr, share = P[n]
            L = st["logs"][rng.integers(len(st["logs"]), size=SIMS)]
            if n not in form:  # the same guess about a player carries through every game he has left
                form[n] = np.exp(rng.normal(0, NOISE_P, (SIMS, 1)) + rng.normal(0, NOISE_S, (SIMS, len(KEYS))))
                for a, b in ((0, 1), (2, 3), (4, 5)):  # volume moves together; accuracy gets its own small swing
                    form[n][:, a] = form[n][:, b] * np.exp(rng.normal(0, NOISE_S / 2, SIMS))
            tot += L * form[n] * share * (rng.random(SIMS) < pr * h)[:, None]
            starts += pr * h * share
    return tot, starts


def finish(A, B, cats):
    """Average category score and the chance each side wins the matchup."""
    won, lost = np.zeros(SIMS), np.zeros(SIMS)
    for c in cats:
        if c["id"] in PCT:
            m, a = PCT[c["id"]]
            x, y = (np.divide(T[:, KI[m]], T[:, KI[a]], out=np.zeros(SIMS), where=T[:, KI[a]] > 0) for T in (A, B))
            eps = 5e-4
        elif c["id"] in CNT:
            x, y = np.round(A[:, KI[CNT[c["id"]]]]), np.round(B[:, KI[CNT[c["id"]]]])
            eps = 1e-9
        else:
            continue
        d = (x - y) * (1 if c["hb"] else -1)
        won += d > eps
        lost += d < -eps
    pa, pb = float((won > lost).mean()), float((won < lost).mean())
    return float(won.mean()), float(lost.mean()), pa + (1 - pa - pb) / 2


def call(ea, eb, pa, n):
    """The printed score: whole categories that add up, with the favorite always on top."""
    fav_a = pa >= .5
    hi = ea if fav_a else eb
    hi = max(n // 2 + 1, min(n, round(hi + (n - ea - eb) / 2)))
    return [hi, n - hi] if fav_a else [n - hi, hi]


def project(W, league, matchups, start, end, live=None):
    """matchups: [{a, b, score, a_stats, b_stats}] with the official week totals so far."""
    first = live["date"] if live else W.today.isoformat()
    days = [x for x in (((date.fromisoformat(start) + timedelta(i)).isoformat()) for i in range((date.fromisoformat(end) - date.fromisoformat(start)).days + 1)) if x >= first]
    cats, out = league["cats"], []
    length = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    w = PRIOR * len(days) / length
    power = {p["team"]: p["score"] for p in league.get("power") or []}
    for m in matchups:
        T, S = {}, {}
        for s in ("a", "b"):
            tk = m[s]
            rng = np.random.default_rng(zlib.crc32(f"{tk}{start}".encode()))
            base = banked(W, tk, m[s + "_stats"], start, live["lines"].get(tk) if live else None)
            T[s], S[s] = team_sims(W, tk, base, days, rng, live)
        ea, eb, pa = finish(T["a"], T["b"], cats)
        left = S["a"] + S["b"]
        if left > .05 and m["a"] in power and m["b"] in power:
            gap = power[m["a"]] - power[m["b"]]
            pa = (1 - w) * pa + w / (1 + np.exp(-PRIOR_ODDS * gap))
            n, pr = ea + eb, max(-4, min(4, PRIOR_CATS * gap))
            ea = (1 - w) * ea + w * (n + pr) / 2
            eb = n - ea
            pa = float(pa)
        out.append({"a": m["a"], "b": m["b"], "now": m["score"], "proj": call(ea, eb, pa, len(cats)) if left > .05 else m["score"][:2],
                    "win": [round(pa, 3), round(1 - pa, 3)], "avg": [round(ea, 2), round(eb, 2)],
                    "starts": [round(S["a"]), round(S["b"])], "done": left <= .05})
    return out


def sides(m):
    """Official totals from a printed matchup ({cats: [{cat, a, b}]})."""
    return {**m, "a_stats": {c["cat"]: c["a"] for c in m["cats"]}, "b_stats": {c["cat"]: c["b"] for c in m["cats"]}}


def window(W, league):
    wk = league["league"]["current_week"]
    w = W.weeks.get(str(wk)) or (league.get("windows") or {}).get("current")
    if w and w.get("start"):
        return w["start"], w.get("week_end") or w["end"]
    s = (league.get("players") or {}).get("current", {}).get("start") or (W.today - timedelta(W.today.weekday())).isoformat()
    return s, (date.fromisoformat(s) + timedelta(6)).isoformat()


def record(path, week, matchups, league, as_of, opening):
    """Keep each week's opening call, and grade the finished ones against the real results."""
    log = load(path, {}) or {}
    if opening:  # a call made once the week is under way is not an opening call
        log.setdefault(str(week), {"as_of": as_of, "calls": [{k: m[k] for k in ("a", "b", "proj", "win")} for m in matchups]})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(log, indent=1))
    hit = n = last = 0
    for g in (league.get("gauntlet") or {}).get("weeks", []):
        if g.get("live") or str(g["week"]) not in log or g["week"] >= week:
            continue
        for c in log[str(g["week"])]["calls"]:
            r = result(g["lines"], c["a"], c["b"], league["cats"])
            if r != .5:
                n += 1
                hit += (r == 1) == (c["win"][0] >= .5)
        last = g["week"]
    return {"right": hit, "of": n, "through": last} if n else None


def result(lines, a, b, cats):
    from .stats import cmp_cat
    s = sum(cmp_cat(lines[a].get(c["id"]), lines[b].get(c["id"]), c["hb"], c["pct"]) for c in cats)
    return 1 if s > 0 else 0 if s < 0 else .5


def all_play(matchups, cats):
    """Who each team would beat this week if it played everyone (the Gauntlet teaser on the landing page)."""
    from .stats import cmp_cat
    L, opp = {}, {}
    for m in matchups:
        L[m["a"]], L[m["b"]] = m["a_stats"], m["b_stats"]
        opp[m["a"]], opp[m["b"]] = m["b"], m["a"]
    if not any(v for s in L.values() for v in s.values()):
        return None
    margin = lambda x, y: sum(cmp_cat(L[x].get(c["id"]), L[y].get(c["id"]), c["hb"], c["pct"]) for c in cats)
    return {t: {"opp": opp[t], "beats": sum(margin(t, o) > 0 for o in L if o != t), "of": len(L) - 1,
                "real": (margin(t, opp[t]) > 0) - (margin(t, opp[t]) < 0)} for t in L}


def slate(W, day):
    """What the pregame Tonight page needs: tonight's NBA games and the first tip."""
    games = W.sched.get(day)
    return None if games is None else {"date": day, "games": games, "tip": W.tips.get(day)}


OUT = ROOT / "docs" / "data" / "proj.json"
LOG = ROOT / "cache" / "proj" / "calls.json"


def save(rows, week, start, end, now, extra):
    OUT.write_text(json.dumps({"week": week, "start": start, "end": end, "generated_at": now.isoformat(timespec="minutes"),
                               "as_of": now.strftime("%-I:%M%p").lower(), **extra, "matchups": rows}, indent=1))
    print("wrote", OUT, "; ".join(f"{m['proj'][0]}-{m['proj'][1]} ({m['win'][0]:.0%})" for m in rows))


def main():
    """From committed files, after the morning wire step (about 5:25am ET). Evenings belong to the Tonight runs."""
    now = datetime.now(ET)
    if 17 <= now.hour and "--force" not in sys.argv:
        return print("projections skipped: Tonight's runs write the evening numbers")
    a = load(ROOT / "docs" / "data" / "league.json")
    if not a or a.get("sample") or not a.get("matchups"):
        return print("projections skipped: no live paper")
    today = (now - timedelta(hours=5)).date()
    if date.fromisoformat(a["date"]) != today - timedelta(1):
        return print(f"projections skipped: the paper is dated {a['date']}, so banked totals would be stale")
    wk, board, through = a["league"]["current_week"], a["matchups"], a["date"]
    t = load(ROOT / "docs" / "data" / "today.json", {}) or {}
    if t.get("final") and not t.get("sample") and t.get("date") == today.isoformat() and t.get("week") == wk:
        board, through, today = t["matchups"], t["date"], today + timedelta(1)  # after the last game, before the paper
    W = World(ROOT, today)
    if not W.box or not W.rosters or not W.sched:
        return print("projections skipped: wire data missing")
    start, end = window(W, a)
    board = [sides(m) for m in board]
    rows = project(W, a, board, start, end)
    save(rows, wk, start, end, now, {"through": through, "live": False, "tonight": slate(W, today.isoformat()), "all_play": all_play(board, a["cats"]),
                                     "record": record(LOG, wk, rows, a, now.isoformat(timespec="minutes"),
                                                      (today - date.fromisoformat(start)).days <= 1)})


def game_left(g):
    """Share of an NBA game still to play."""
    if g["state"] == "pre":
        return 1.0
    if g["state"] != "in":
        return 0.0
    try:
        m, s = (g.get("clock") or "0:00").split(":") if ":" in (g.get("clock") or "") else (0, g.get("clock") or 0)
        q = float(m) + float(s) / 60
    except ValueError:
        q = 6
    return max(0.0, min(1.0, ((4 - min(4, g.get("period") or 1)) * 12 + q) / 48))


def live(d, games):
    """Tonight's version: official live totals, tonight's real lineups, and only what is left of each game."""
    a = load(ROOT / "docs" / "data" / "league.json")
    if not a or a.get("sample") or not games:
        return None
    W = World(ROOT, date.fromisoformat(d["date"]))
    if not W.box or not W.rosters or not W.sched or d["week"] != a["league"]["current_week"]:
        return None
    lv = {"date": d["date"], "left": {norm(t): game_left(g) for g in games for t in g["teams"]}, "lines": d["lines"],
          "slots": {tk: {key(l["name"]): l.get("pos") for l in ls} for tk, ls in d["lines"].items()},
          "playing": {key(l["name"]) for ls in d["lines"].values() for l in ls if any(v for v in (l.get("stats") or {}).values() if v and v != [0, 0])}}
    # tonight's rosters are the truth (adds and drops since the wire ran)
    for tk, ls in d["lines"].items():
        old = {key(p["name"]): p for p in (W.rosters.get(tk) or {}).get("players", [])}
        W.rosters[tk] = {"players": [{**old.get(key(l["name"]), {"eligible": [l.get("pos")]}), "name": l["name"], "nba": l.get("nba"), "slot": l.get("pos")} for l in ls]}
    w = d.get("window") or {}
    start, end = (w["start"], w["week_end"]) if w.get("week_end") else window(W, a)
    rows = project(W, a, d["matchups"], start, end, lv)
    prev = load(OUT, {}) or {}
    save(rows, d["week"], start, end, d["now"], {"through": d["date"], "live": True, "all_play": all_play(d["matchups"], a["cats"]), "record": prev.get("record")})
    return rows


if __name__ == "__main__":
    main()

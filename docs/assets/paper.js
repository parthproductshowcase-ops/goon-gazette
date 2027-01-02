// Shared by This Week (index.html) and Stats (stats.html): loads the paper, lays Tonight's live
// numbers over it and fills whichever page is open (<html data-page="week|stats">).
const PAGE = document.documentElement.dataset.page;
siteNav(PAGE === "stats" ? "stats" : "paper");

// Stats tabs: one panel at a time; the hash remembers which. Old links (#race) still land.
const TABS = ["standings","gauntlet","players","waivers"];
let MYID = null;  // the reader's Yahoo team id (gg_who via polls.json rosters)
function showTab(id, push){
  if (id === "race") id = "standings";
  if (!TABS.includes(id)) id = "standings";
  TABS.forEach(t => { $(t).hidden = t !== id; });
  document.querySelectorAll("nav.tabs a").forEach(a => a.setAttribute("aria-current", a.dataset.tab === id ? "true" : "false"));
  if (push) { history.replaceState(null, "", "#" + id); document.querySelector("nav.tabs").scrollIntoView({block: "start"}); }
  else window.scrollTo({top: 0});
  gc.once("tab/" + id);
}
if (PAGE === "stats") {
  document.querySelectorAll("nav.tabs a").forEach(a => a.addEventListener("click", e => { e.preventDefault(); showTab(a.dataset.tab, true); }));
  window.addEventListener("hashchange", () => showTab(location.hash.slice(1), false));
  showTab(location.hash.slice(1), false);
} else gc.once("tab/current");

let CARDS = null;  // docs/cards/index.json: which share PNGs exist
const tid = tk => String(tk).split(".t.").pop();
const thruDate = a => a.date ? new Date(a.date + "T12:00:00").toLocaleDateString("en-US", {weekday: "short", month: "short", day: "numeric"}) : "today";
function render(a){
  const T = a.teams, nm = tk => esc(T[tk]?.name || tk), mg = tk => esc(T[tk]?.manager || "");
  const cat = {}; a.cats.forEach(c => cat[c.id] = c);
  const fmt = (id, v) => fmtStat(v, cat[id]?.pct);
  const half = v => (Math.round(v * 2) / 2).toString().replace(/\.0$/, "");
  const pct = v => v >= .995 && v < 1 ? ">99%" : v > 0 && v < .005 ? "<1%" : Math.round(v * 100) + "%";
  // early in the season the sims can't tell 63% from 67%: round to the nearest 5 until week 8 (race.coarse)
  const pct5 = v => v >= .975 ? ">95%" : v > 0 && v < .025 ? "<5%" : "~" + Math.round(v * 20) * 5 + "%";

  if ($("lg")) $("lg").textContent = `The daily paper of ${a.league?.name || "the league"}, ${a.cats.length}-category head-to-head`;
  const d = a.date ? new Date(a.date + "T12:00:00") : new Date();
  $("dl1").textContent = d.toLocaleDateString("en-US", {weekday:"long", month:"short", day:"numeric"});
  $("dl2").textContent = a.preseason ? "Preseason" : `Wk ${a.league?.current_week ?? ""}`;
  if (a.preview){
    const b = $("banner"); b.hidden = false;
    b.innerHTML = `<b>Preview.</b> Your real league, read from Yahoo's pages through ${new Date(a.date + "T12:00:00").toLocaleDateString("en-US", {weekday: "short", month: "short", day: "numeric"})}. Only people with this link see it; everyone else still sees the chains.`;
  }
  if (a.sample){
    if (PREVIEW) { const b = $("banner"); b.hidden = false; b.innerHTML = `<b>Preview.</b> Sample league with made-up teams and numbers, so you can click around. Your real league replaces it the morning after the Yahoo API opens.`; }
    else if (PAGE === "stats") { location.replace("index.html#current"); return; }
    else lockdown();
  }

  // standouts: top players and waiver plays
  const PL = a.players || {};
  const catLabel = id => esc(cat[id]?.name);
  const statChip = (ln, id) => {
    const v = ln[id];
    if (v == null) return "";
    return `<span class="chip">${Array.isArray(v) ? fmtPct(v[0]) : Math.round(v)} ${catLabel(id)}</span>`;
  };
  const playerRows = list => list?.length ? list.map((x, i) => `<div class="prow"><span class="pr-rank">${i + 1}</span>
      <div class="pr-main"><b>${esc(x.name)}</b><small>${nm(x.team)} · ${x.games} game${x.games === 1 ? "" : "s"}</small>
      <div>${x.best.map(id => statChip(x.line, id)).join("")}</div></div>
      <span class="pr-val num">${x.value > 0 ? "+" : ""}${x.value.toFixed(1)}</span></div>`).join("")
    : `<p class="empty">No games yet.</p>`;
  const acqText = q => {
    const dt = new Date(q.date + "T12:00:00").toLocaleDateString("en-US", {month: "short", day: "numeric"});
    return `Added ${dt}${q.source === "waivers" ? " off waivers" : " as a free agent"}${q.faab ? ` for $${q.faab}` : ""}`;
  };
  const sc = s => `${s[0]}–${s[1]}${s[2] ? "–" + s[2] : ""}`;
  const playRows = (list, live) => list?.length ? list.map((x, i) => {
    const sw = x.flipped;
    return `<div class="play">
      <div class="play-top"><span class="play-rank">${i + 1}</span>
        <div class="play-who"><b>${nm(x.team)}</b><small>${mg(x.team)} picked up</small></div>
        <div class="play-player"><b>${esc(x.name)}</b><small>${acqText(x.acquired)}</small></div></div>
      <div class="ww"><div class="ww-cell"><span class="label">With him</span><b class="num">${sc(x.score)}</b></div>
        <div class="ww-cell"><span class="label">Without him</span><b class="num">${sc(x.without)}</b></div>
        <div class="ww-cell verdict ${sw ? "flip" : ""}"><span class="label">${live ? "Right now" : "Result"}</span><b>${sw ? (live ? "Swinging it" : "Swung it") : `+${x.net} cat${x.net > 1 ? "s" : ""}`}</b></div></div>
      <div class="play-cats"><span class="label">Impact</span>${x.swung.map(id => `<span class="chip g">${catLabel(id)}</span>`).join("")}<small class="muted">vs ${nm(x.opp)}</small></div>
    </div>`;
  }).join("") : `<p class="empty">No pickups have swung a matchup ${live ? "yet" : "this week"}.</p>`;

  if (PAGE === "stats") { renderStats(); gauntlet(a); fifty(); }
  else { renderWeek(); blockCard(nm); }

  function renderWeek(){
  const r = a.recap || {};
  if (r.headline && !/ Runs the Town$/.test(r.headline)) {  // the template fallback has no real headline
    $("sq-head").textContent = r.headline;
    $("sq-sub").textContent = r.subhead || "";
    $("sq-sub").hidden = !r.subhead;
    $("sq-lead").hidden = false;
  }
  if (a.live?.copy) $("sq-h").innerHTML = `Squawk Box <b class="dot">&bull;</b> <span class="live-tag">${a.live.final ? "Tonight final" : "Live " + esc(a.live.as_of)}</span>`;
  $("zings").innerHTML = (r.zingers || []).slice(0, 8).map(z => `<div class="zing"><b>${esc(z.team)}</b><span>${esc(z.line)}</span></div>`).join("");

  // 2. matchups, closest first
  const started = m => m.cats.some(c => c.a || c.b);
  const isMine = m => MYID != null && (m.a.endsWith(".t." + MYID) || m.b.endsWith(".t." + MYID));
  const tier = m => {
    if (!started(m)) return [2, "Not started"];
    const gap = Math.abs(m.score[0] - m.score[1]), sw = m.cats.filter(c => c.swing).length;
    if (gap <= 1 && sw >= 1) return [0, "Down to the wire"];
    if (gap <= 1) return [0, "Dead even"];
    if (gap <= 3 && sw >= 2) return [1, "Heating up"];
    if (gap <= 3) return [1, "Trading punches"];
    if (gap <= 5) return [3, "Slipping away"];
    return [4, "Getting embarrassed"];
  };
  const closeness = m => Math.abs(m.score[0] - m.score[1]) - 0.4 * m.cats.filter(c => c.swing).length;
  const ordered = [...a.matchups].sort((x, y) => (isMine(y) - isMine(x)) || closeness(x) - closeness(y));
  const short = tk => { const n = T[tk]?.name || tk; return n.length > 16 ? n.slice(0, 15).trim() + "…" : n; };
  $("scores").innerHTML = ordered.map((m, i) => {
    const [tl, tt] = tier(m), aw = m.score[0] > m.score[1], bw = m.score[1] > m.score[0];
    return `<a href="#current" data-mu="${i}" class="${isMine(m) ? "mine" : ""}"><span class="st ${tl <= 1 ? "live" : tl === 2 ? "off" : ""}">${isMine(m) ? "Your fight" : tt}</span>
      <span class="tm ${aw ? "w" : ""}">${esc(short(m.a))}</span><span class="sc ${bw ? "l" : ""} num">${m.score[0]}</span>
      <span class="tm ${bw ? "w" : ""}">${esc(short(m.b))}</span><span class="sc ${aw ? "l" : ""} num">${m.score[1]}</span></a>`;
  }).join("");
  document.querySelectorAll("#scores a").forEach(el => el.addEventListener("click", e => {
    e.preventDefault();
    document.getElementById("mu-" + el.dataset.mu)?.scrollIntoView({behavior: "smooth", block: "start"});
  }));
  $("mu").innerHTML = ordered.length ? ordered.map((m, i) => {
    const [tl, tt] = tier(m), mine = isMine(m);
    const row = c => `<tr class="${c.swing?"sw":""}"><td class="v va ${c.lead==="a"?"lead":""}">${fmt(c.cat,c.a)}</td><td class="c">${esc(cat[c.cat]?.name)}</td><td class="v vb ${c.lead==="b"?"lead":""}">${fmt(c.cat,c.b)}</td></tr>`;
    const sw = m.cats.filter(c => c.swing), rest = m.cats.filter(c => !c.swing);
    return `<article class="mu${mine ? " mine" : ""}" id="mu-${i}">
      <div class="mu-tier"><span class="tier t${tl}">${mine ? `Your fight <b class="dot">&bull;</b> ${tt}` : tt}</span>${shareBtn(a.live?.matchups ? null : CARDS?.matchups?.[`${tid(m.a)}-${tid(m.b)}`], "matchup", `${T[m.a]?.name} ${m.score[0]}-${m.score[1]} ${T[m.b]?.name}, week ${a.league?.current_week}. goongazette.com`)}</div>
      <div class="mu-top"><div class="mu-team">${nm(m.a)}<small>${mg(m.a)}</small></div>
      <div class="mu-score">${m.score[0]}–${m.score[1]}${m.score[2]?`<span class="t">–${m.score[2]}</span>`:""}</div>
      <div class="mu-team b">${nm(m.b)}<small>${mg(m.b)}</small></div></div>
      ${projLine(a.proj, m.a, m.b, nm)}
      <div class="hp" aria-hidden="true"><i class="a" style="flex:${m.score[0]||0.2}"></i><i class="t" style="flex:${m.score[2]||0.0001}"></i><i class="b" style="flex:${m.score[1]||0.2}"></i></div>
      <table class="cats">${sw.map(row).join("")}</table>
      <details><summary><span class="c-all">All ${m.cats.length} categories</span><span class="c-sw">Clutch categories</span></summary><table class="cats">${rest.map(row).join("")}</table></details>
    </article>`;
  }).join("") : `<p class="empty">No matchups yet.</p>`;

    $("cw-title").innerHTML = `The Fights <b class="dot">&bull;</b> Week ${a.league?.current_week ?? ""}${a.live?.matchups ? ` <b class="dot">&bull;</b> <span class="live-tag">${a.live.final ? "Tonight final" : "Live " + esc(a.live.as_of)}</span>` : ""}`;
    $("cw-plays").innerHTML = playRows(a.players?.current?.top_plays, true);
  }

  function renderStats(){
  // Standings: real rank, playoff odds and the Gazette's power rank in one table
  const R = a.race, standBy = a.standings || {}, PW = Object.fromEntries((a.power || []).map(p => [p.team, p]));
  const n = R?.playoff_teams, op = R?.coarse ? pct5 : pct;
  const list = R?.rows?.length ? R.rows : Object.entries(standBy).map(([team, s]) => ({team, ...s})).sort((x, y) => x.rank - y.rank);
  const pwMove = p => !p || !p.move ? "" : `<span class="mv ${p.move > 0 ? "up" : "dn"}">${p.move > 0 ? "▲" : "▼"}${Math.abs(p.move)}</span>`;
  if (list.length){
    $("race-title").innerHTML = `Victory Road${R ? ` <b class="dot">&bull;</b> ${R.weeks_left} week${R.weeks_left === 1 ? "" : "s"} left` : ""}`;
    $("race-sub").textContent = R ? `Top ${n} make the playoffs. Games through ${R.through ? thruDate({date: R.through}) : thruDate(a)}${R.through ? `, re-run after ${R.after === "final" ? "the last game" : "the late games"}` : ""}.` : `Games through ${thruDate(a)}.`;
    $("rc").innerHTML = list.map((x, i) => {
      const has = x.playoff_odds != null, p = PW[x.team], mine = MYID != null && x.team.endsWith(".t." + MYID);
      const mv = !has || x.odds_move == null || Math.abs(x.odds_move) < .01 ? "" : `<span class="mv ${x.odds_move > 0 ? "up" : "dn"}">${x.odds_move > 0 ? "▲" : "▼"}${Math.round(Math.abs(x.odds_move) * 100)}</span>`;
      const sep = has && i === n ? `<tr class="po-line"><td colspan="7"><span>Playoff line</span></td></tr>` : "";
      const back = x.back ? `${half(x.back)} back` : i === 0 ? "first" : "";
      return `${sep}<tr class="${has && i >= n ? "out" : "in"}${mine ? " me" : ""}"><td class="rk">${x.rank}</td>
        <td class="tm"><b>${nm(x.team)}</b><small>${mg(x.team)}</small><small class="st-rec num">${x.w}-${x.l}${x.t ? "-" + x.t : ""}${back ? ` · ${back}` : ""}</small></td>
        <td class="st-odds">${has ? `<div class="odds"><div class="bar"><i style="width:${Math.max(2, x.playoff_odds * 100)}%"></i></div><b class="num">${op(x.playoff_odds)}</b>${mv}</div>` : "–"}</td>
        <td class="num r wide">${has ? op(x.top_seed_odds) : "–"}</td><td class="num r wide">${x.proj_w ?? "–"}</td>
        <td class="st-pw r"><b class="num">${p ? p.rank : "–"}</b>${pwMove(p)}</td></tr>`;
    }).join("");
    $("race-how").innerHTML = `<b>Playoff odds:</b> ${R ? `${R.sims.toLocaleString()} simulated seasons of the remaining schedule, each category decided by the two teams' all-play strength so far.${R.coarse ? " Rounded to the nearest 5 until week 8." : ""}` : "start after week 1."} <b>Power rank:</b> 70% season category totals, 30% last week's, across all ${a.cats.length} categories. Arrows are moves since the last paper.`;
  } else $("rc").innerHTML = `<tr><td colspan="7" class="empty">The race starts after week 1.</td></tr>`;

  const WK = a.players?.current;
  $("cw-players").innerHTML = playerRows(WK?.top_players);
  // waiver wire review
  const WW = PL.waiver;
  const grade = v => v == null ? "–" : v >= 4 ? "A+" : v >= 2 ? "A" : v >= 1 ? "B+" : v >= 0 ? "B" : v >= -1.5 ? "C" : v >= -3 ? "D" : "F";
  const gcls = v => v == null ? "" : v >= 1 ? "g-good" : v >= -1.5 ? "g-mid" : "g-bad";
  if (WW){
    $("ww-title").innerHTML = `Waiver Wire <b class="dot">&bull;</b> Week ${WW.week} <b class="dot">&bull;</b> ${WW.total_adds} add${WW.total_adds === 1 ? "" : "s"} this week`;
    const adds = WW.moves.flatMap(m => m.adds.map(x => ({...x, team: m.team, date: m.date})));
    const played = adds.filter(x => x.games > 0);
    const box = (label, player, team, g, extra, hot) => `<div class="award ${hot ? "hot" : ""}"><span class="label">${label}</span>
      <h3>${player ? `<mark>${esc(player)}</mark>` : "–"}</h3>
      <p>${team ? `<b>${nm(team)}</b>` : ""}${g != null ? ` <span class="gr">Grade <b class="${gcls(g)}">${grade(g)}</b></span>` : ""}${extra ? `<br>${extra}` : ""}</p></div>`;
    const gp = n => `${n} game${n === 1 ? "" : "s"}`;
    const aw = [];
    if (WW.best_pickup) aw.push(box("Pickup of the week", WW.best_pickup.player, WW.best_pickup.team, WW.best_pickup.pg, gp(WW.best_pickup.games), true));
    const worst = [...played].sort((x, y) => x.pg - y.pg)[0];
    if (worst && worst.pg < 0) aw.push(box("Waiver wire crime", worst.player, worst.team, worst.pg, gp(worst.games)));
    if (WW.splash) aw.push(box("Biggest FAAB splash", WW.splash.player, WW.splash.team, WW.splash.pg, `$${WW.splash.faab} of budget`));
    const bargain = [...played].filter(x => !x.faab).sort((x, y) => y.pg - x.pg)[0];
    if (bargain && bargain.pg > 0) aw.push(box("Bargain of the week", bargain.player, bargain.team, bargain.pg, `Free, ${gp(bargain.games)}`));
    if (WW.trash) aw.push(box("One man's trash", WW.trash.player, WW.trash.now, WW.trash.value, `Dropped by ${nm(WW.trash.dropped_by)}, ${gp(WW.trash.games)}`));
    if (WW.busiest) aw.push(`<div class="award"><span class="label">Busiest GM</span><h3>${nm(WW.busiest.team)}</h3><p><b>${WW.busiest.adds} adds</b> in one week</p></div>`);
    const workhorse = [...played].sort((x, y) => y.games - x.games || y.pg - x.pg)[0];
    if (workhorse && workhorse !== bargain) aw.push(box("Most games played", workhorse.player, workhorse.team, workhorse.pg, gp(workhorse.games)));
    const movers = new Set(WW.moves.map(m => m.team));
    const quiet = Object.keys(T).filter(tk => !movers.has(tk));
    if (quiet.length) aw.push(`<div class="award"><span class="label">Asleep at the wheel</span><h3>${quiet.length} team${quiet.length === 1 ? "" : "s"}</h3><p>Not one move: <b>${quiet.slice(0, 3).map(nm).join(", ")}</b>${quiet.length > 3 ? ` and ${quiet.length - 3} more` : ""}</p></div>`);
    const streamer = (() => { const c = {}; adds.filter(x => x.games <= 1).forEach(x => c[x.team] = (c[x.team] || 0) + 1); const t = Object.entries(c).sort((a, b) => b[1] - a[1])[0]; return t && t[1] >= 2 ? t : null; })();
    if (aw.length < 8 && streamer) aw.push(`<div class="award"><span class="label">Rental car GM</span><h3>${nm(streamer[0])}</h3><p><b>${streamer[1]} one-game rentals</b></p></div>`);
    $("ww-awards").innerHTML = aw.slice(0, 8).join("");
    $("ww-moves").innerHTML = WW.moves.length ? WW.moves.map(m => {
      const dt = new Date(m.date + "T12:00:00").toLocaleDateString("en-US", {weekday: "short", month: "short", day: "numeric"});
      const add = m.adds.map(x => `<b>${esc(x.player)}</b><small class="muted"> ${x.source === "waivers" ? "waivers" : "FA"}${x.faab ? " $" + x.faab : ""} · ${x.games} gp</small>`).join("<br>") || "–";
      const g = m.adds.map(x => `<span class="badge ${gcls(x.pg)}">${grade(x.pg)}</span>`).join(" ") || "–";
      const drop = m.drops.map(x => esc(x.player)).join(", ") || "–";
      return `<tr><td class="num wide">${dt}</td><td class="tm"><b>${nm(m.team)}</b><small class="slim">${dt}</small></td><td>${add}${m.drops.length ? `<small class="muted slim">Dropped ${drop}</small>` : ""}</td><td class="c">${g}</td><td class="muted wide">${drop}</td></tr>`;
    }).join("") : `<tr><td colspan="5" class="empty">No waiver activity last week.</td></tr>`;
  } else {
    $("ww-awards").innerHTML = `<p class="empty">Waiver review starts after week 1.</p>`;
  }

  }

  $("gen").textContent = a.generated_at ? `Updated ${new Date(a.generated_at).toLocaleString("en-US",{month:"short",day:"numeric",hour:"numeric",minute:"2-digit"})}` : "";
}

// The Gauntlet: every team against every team, every category (data: a.gauntlet, from stats.gauntlet)
function gauntlet(a){
  const G = a.gauntlet, T = a.teams;
  if (!G || !G.weeks?.length){ $("gt-hero").innerHTML = `<p class="empty">The Gauntlet opens once the first games are in.</p>`; return; }
  const DISP = {};  // display names from polls.json (Yahoo nicknames like "parth s" otherwise)
  const nm = tk => esc(T[tk]?.name || tk), mg = tk => esc(DISP[tk] || T[tk]?.manager || "");
  const cats = a.cats, CAT = Object.fromEntries(cats.map(c => [c.id, c]));
  const cmp = (x, y, c) => x == null || y == null ? 0 : Math.abs(x - y) < (c.pct ? 1e-4 : 1e-9) ? 0 : (x > y ? 1 : -1) * (c.hb ? 1 : -1);
  const sc = s => `${s[0]}-${s[1]}${s[2] ? "-" + s[2] : ""}`;
  const store = { get: k => { try { return localStorage.getItem(k); } catch (e) { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} } };
  const S = { w: G.weeks.length - 1, me: null, b: null };

  function play(L){  // every pair, every category
    const teams = Object.keys(L), res = {};
    teams.forEach(t => {
      res[t] = { vs: {}, rec: [0, 0, 0], cat: [0, 0, 0], byCat: Object.fromEntries(cats.map(c => [c.id, [0, 0, 0]])) };
      teams.forEach(o => {
        if (o === t) return;
        const cells = cats.map(c => cmp(L[t][c.id], L[o][c.id], c)), s = [0, 0, 0];
        cells.forEach((r, i) => { const k = r > 0 ? 0 : r < 0 ? 1 : 2; s[k]++; res[t].cat[k]++; res[t].byCat[cats[i].id][k]++; });
        res[t].vs[o] = { cells, s };
        res[t].rec[s[0] > s[1] ? 0 : s[1] > s[0] ? 1 : 2]++;
      });
    });
    return res;
  }
  const apw = r => r.rec[0] + r.rec[2] / 2, catPct = r => (r.cat[0] + r.cat[2] / 2) / ((r.cat[0] + r.cat[1] + r.cat[2]) || 1);
  const verdict = (real, r, n) => {
    if (!real) return null;
    const won = real.s[0] > real.s[1], lost = real.s[1] > real.s[0], half = n / 2, w = apw(r);
    if (won) return w >= half ? ["Legit", "g-good"] : ["Gift", "g-mid"];
    if (lost) return w > half ? ["Robbed", "g-blue"] : ["Exposed", "g-bad"];
    return ["Even", ""];
  };

  // a manager's own team, from the name they signed on Picks or the Trade Block
  getJSON("data/polls.json").then(c => {
    const byId = Object.fromEntries((c.managers || []).map(m => [m.id, m.name])), keyOf = id => Object.keys(T).find(tk => tk.endsWith(".t." + id));
    Object.entries(c.rosters?.teams || {}).forEach(([mid, r]) => { const k = keyOf(r.team_id); if (k && byId[mid]) DISP[k] = byId[mid]; });
    const R = c.rosters?.teams?.[store.get("gg_who")];
    if (R && !store.get("gg_gt")) { const k = keyOf(R.team_id); if (k) S.me = k; }
    draw();
  }).catch(() => {});
  const saved = store.get("gg_gt");
  if (saved) S.me = Object.keys(T).find(tk => tk.endsWith(".t." + saved)) || null;

  function draw(){
    const W = G.weeks[S.w], L = W.lines, R = play(L), teams = Object.keys(L), n = teams.length - 1;
    const order = [...teams].sort((x, y) => apw(R[y]) - apw(R[x]) || catPct(R[y]) - catPct(R[x]) || (T[x]?.name || "").localeCompare(T[y]?.name || ""));
    if (!S.me || !L[S.me]) S.me = order[0];
    const me = S.me, my = R[me], opp = W.opp[me], real = opp ? my.vs[opp] : null;
    if (!S.b || S.b === me || !L[S.b]) S.b = opp && L[opp] ? opp : order.find(t => t !== me);
    const thru = W.through ? new Date(W.through + "T12:00:00").toLocaleDateString("en-US", {weekday: "short", month: "short", day: "numeric"}) : "";

    $("gt-title").innerHTML = `The Gauntlet <b class="dot">&bull;</b> Week ${W.week}${W.live ? ` <b class="dot">&bull;</b> Live` : ""}`;
    $("gt-sub").textContent = W.live ? `Your schedule is luck. This is every team against every team, category by category, with games through ${thru}${W.tonight ? " (live)" : ""}. Updates every 30 minutes on game nights.`
      : `Week ${W.week} is final. Every team against every team, category by category.`;
    $("gt-weeks").innerHTML = G.weeks.length > 1 ? G.weeks.map((w, i) => `<button class="chip${i === S.w ? " on" : ""}" data-w="${i}">Week ${w.week}${w.live ? " (live)" : ""}</button>`).reverse().join("") : "";
    $("gt-teams").innerHTML = order.map(t => `<button class="chip${t === me ? " on" : ""}" data-t="${t}">${mg(t) || nm(t)}</button>`).join("");

    // the verdict on the picked team
    const v = verdict(real, my, n), w = my.rec[0], l = my.rec[1], rank = order.indexOf(me) + 1;
    const bc = cats.map(c => ({ c, s: my.byCat[c.id] })), best = [...bc].sort((x, y) => (y.s[0] + y.s[2] / 2) - (x.s[0] + x.s[2] / 2))[0], worst = [...bc].sort((x, y) => (x.s[0] + x.s[2] / 2) - (y.s[0] + y.s[2] / 2))[0];
    const up = real && real.s[0] > real.s[1], down = real && real.s[1] > real.s[0];
    const realTxt = !real ? "" : W.live ? `${up ? "Up" : down ? "Down" : "Tied"} ${sc(real.s)} ${up ? "on" : down ? "to" : "with"} <b>${nm(opp)}</b>` : `${up ? "Beat" : down ? "Lost to" : "Tied"} <b>${nm(opp)}</b> ${sc(real.s)}`;
    const roast = !v ? "" : {
      Legit: `And beats ${w} of ${n}. No luck involved, unfortunately for everyone else.`,
      Gift: `But loses to ${l} of ${n}. The schedule is doing the heavy lifting.`,
      Robbed: `Yet beats ${w} of ${n}. Drew the wrong opponent at the wrong time.`,
      Exposed: `And loses to ${l} of ${n}. Not unlucky. Just bad.`,
      Even: `Beats ${w} of ${n}, loses to ${l}. Perfectly mediocre.`
    }[v[0]];
    $("gt-hero").innerHTML = `<div class="award hot gt-v">
      <div class="gt-vtop"><span class="label">${nm(me)} <small>${mg(me)}</small></span>${v ? `<span class="badge ${v[1]}">${v[0]}</span>` : ""}${shareBtn(!W.tonight && CARDS?.gauntlet_week === W.week ? CARDS?.gauntlet?.[tid(me)] : null, "gauntlet", `${T[me]?.name} beats ${w} of ${n} in The Gauntlet, week ${W.week}. goongazette.com/stats.html#gauntlet`)}</div>
      <h3>Beats ${w} of ${n}${my.rec[2] ? `, ties ${my.rec[2]}` : ""}</h3>
      <p>${realTxt}${realTxt ? ". " : ""}${esc(roast)}</p>
      <div class="gt-facts"><span><i>All-play rank</i><b>${ordinal(rank)} of ${n + 1}</b></span><span><i>Category record</i><b>${sc(my.cat)}</b></span>
        <span><i>Owns</i><b>${esc(best.c.name)} ${sc(best.s)}</b></span><span><i>Bullied in</i><b>${esc(worst.c.name)} ${sc(worst.s)}</b></span></div></div>`;

    // vs everyone, every category
    $("gt-board-h").innerHTML = `${nm(me)} vs everyone <b class="dot">&bull;</b> Week ${W.week}`;
    const rows = teams.filter(t => t !== me).sort((x, y) => (t => t === opp ? -1 : 0)(x) - (t => t === opp ? -1 : 0)(y) || (my.vs[y].s[0] - my.vs[y].s[1]) - (my.vs[x].s[0] - my.vs[x].s[1]));
    const cell = r => r > 0 ? `<td class="cw">W</td>` : r < 0 ? `<td class="cl">L</td>` : `<td class="ct">T</td>`;
    const res = s => s[0] > s[1] ? "w" : s[1] > s[0] ? "l" : "t";
    $("gt-board").innerHTML = `<thead><tr><th class="tm">Opponent</th><th class="s">Score</th>${cats.map(c => `<th>${esc(c.name)}</th>`).join("")}</tr></thead><tbody>` +
      rows.map(o => { const x = my.vs[o]; return `<tr data-o="${o}" class="${o === opp ? "real" : ""}${o === S.b ? " pick" : ""}" tabindex="0"><td class="tm"><b>${nm(o)}</b><small>${mg(o)}${o === opp ? ` <i class="gt-real">Real matchup</i>` : ""}</small></td><td class="s ${res(x.s)}">${sc(x.s)}</td>${x.cells.map(cell).join("")}</tr>`; }).join("") +
      `</tbody><tfoot><tr><td class="tm">Won vs the field</td><td class="s">${sc(my.rec)}</td>${cats.map(c => { const s = my.byCat[c.id], p = (s[0] + s[2] / 2) / n; return `<td class="${p >= .67 ? "fw" : p <= .33 ? "fl" : "fm"}">${s[0]}</td>`; }).join("")}</tr></tfoot>`;

    // head to head
    const opt = sel => order.map(t => `<option value="${t}"${t === sel ? " selected" : ""}>${esc(T[t]?.name || t)} (${mg(t)})</option>`).join("");
    $("gt-a").innerHTML = opt(me); $("gt-b").innerHTML = opt(S.b);
    const h = R[me].vs[S.b] || { cells: [], s: [0, 0, 0] }, isReal = S.b === opp;
    $("gt-h2h").innerHTML = `<div class="mu-top gt-mt"><div class="mu-team">${nm(me)}<small>${mg(me)}</small></div>
        <div class="mu-score">${h.s[0]}–${h.s[1]}${h.s[2] ? `<span class="t">–${h.s[2]}</span>` : ""}</div>
        <div class="mu-team b">${nm(S.b)}<small>${mg(S.b)}</small></div></div>
      <p class="gt-hn">${isReal ? "This is the real matchup." : real ? `Real matchup: ${sc(real.s)} vs ${nm(opp)}. This one would be ${h.s[0] > h.s[1] ? "a win" : h.s[1] > h.s[0] ? "a loss" : "a tie"}.` : ""}</p>
      <table class="cats">${cats.map((c, i) => { const r = h.cells[i]; return `<tr><td class="v va ${r > 0 ? "lead" : ""}">${fmtStat(L[me][c.id], c.pct)}</td><td class="c">${esc(c.name)}</td><td class="v vb ${r < 0 ? "lead" : ""}">${fmtStat(L[S.b][c.id], c.pct)}</td></tr>`; }).join("")}</table>`;

    // all-play standings
    $("gt-stand").innerHTML = `<thead><tr><th>#</th><th class="tm">Team</th><th class="r">All-play</th><th class="r">Cat %</th><th class="r">Real</th><th></th></tr></thead><tbody>` +
      order.map((t, i) => { const r = R[t], o = W.opp[t], rl = o && R[t].vs[o], vv = verdict(rl, r, n);
        return `<tr data-t="${t}" class="${t === me ? "me" : ""}" tabindex="0"><td class="rk">${i + 1}</td><td class="tm"><b>${nm(t)}</b><small>${mg(t)}</small></td><td class="num r">${sc(r.rec)}</td><td class="num r">${fmtPct(catPct(r))}</td><td class="num r">${rl ? sc(rl.s) : "–"}</td><td>${vv && vv[0] !== "Even" ? `<span class="badge ${vv[1]}">${vv[0]}</span>` : ""}</td></tr>`; }).join("") + `</tbody>`;
  }

  const pickMe = t => { if (!t) return; S.me = t; store.set("gg_gt", t.split(".t.").pop()); gc.once("gauntlet/team"); draw(); };
  $("gt-teams").addEventListener("click", e => pickMe(e.target.closest("[data-t]")?.dataset.t));
  $("gt-stand").addEventListener("click", e => { const t = e.target.closest("[data-t]")?.dataset.t; if (t) { pickMe(t); $("gt-hero").scrollIntoView({behavior: "smooth", block: "start"}); } });
  $("gt-weeks").addEventListener("click", e => { const w = e.target.closest("[data-w]")?.dataset.w; if (w != null) { S.w = +w; draw(); } });
  const openH2H = o => { if (!o) return; S.b = o; gc.once("gauntlet/h2h"); draw(); $("gt-h2h-card").scrollIntoView({behavior: "smooth", block: "start"}); };
  $("gt-board").addEventListener("click", e => openH2H(e.target.closest("[data-o]")?.dataset.o));
  $("gt-board").addEventListener("keydown", e => { if (e.key === "Enter") openH2H(e.target.closest("[data-o]")?.dataset.o); });
  $("gt-a").addEventListener("change", e => { if (e.target.value === S.b) S.b = null; pickMe(e.target.value); });
  $("gt-b").addEventListener("change", e => { S.b = e.target.value; if (S.b === S.me) S.b = null; gc.once("gauntlet/h2h"); draw(); });
  draw();
}

Promise.all([
  getJSON("data/polls.json").then(c => { MYID = myTeamId(c); }).catch(() => {}),
  // preview tabs read the real-league preview (built from Yahoo's pages) when there is one
  (PREVIEW ? fetch("data/preview/league.json", {cache:"no-store"}).then(r => r.ok ? r.json() : Promise.reject()).catch(() => null) : Promise.resolve(null))
    .then(p => p || fetch("data/league.json", {cache:"no-store"}).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })),
  fetch("data/tonight.json", {cache:"no-store"}).then(r => r.ok ? r.json() : null).catch(() => null),
  fetch("data/today.json", {cache:"no-store"}).then(r => r.ok ? r.json() : null).catch(() => null),
  shareCards().then(c => { if (c && !c.sample) CARDS = c; })
]).then(([, a, t, td]) => {
    if (CARDS && CARDS.date !== a.date) CARDS = null;  // cards from another paper: don't offer them
    // the evening edition wins while it is newer than the morning paper
    if (t && t.generated_at && a.generated_at && t.generated_at >= a.generated_at && !t.sample === !a.sample){
      a.matchups = t.matchups || a.matchups;
    }
    liveOverlay(a, td);
    return projections(a.league?.current_week, a.live?.date || a.date).then(p => { if (!a.sample) a.proj = p; render(a); });
  })
  .catch(e => { ($("zings") || $("race-strip")).innerHTML = `<div class="zing"><b>Presses jammed</b><span>Couldn't load today's data. The morning build may have failed; check the GitHub Actions log.</span></div>`; console.error(e); });

// Tonight's runs (every 30 minutes on game nights) carry the live scoreboard, the Gauntlet's live week and,
// once every game is final, re-run playoff odds. Until the 5am paper lands they replace the morning numbers.
function liveOverlay(a, td){
  if (!td || td.sample || a.sample || !td.date || !a.date || td.date <= a.date) return;
  if (td.week !== a.league?.current_week || !(td.generated_at >= (a.generated_at || ""))) return;
  a.live = {as_of: td.as_of, final: !!td.final, date: td.date};
  if (td.matchups?.length) { a.matchups = td.matchups; a.live.matchups = true; }
  const W = td.gauntlet;
  if (W && a.gauntlet?.weeks) {
    W.tonight = true;
    const i = a.gauntlet.weeks.findIndex(w => w.week === W.week);
    if (i >= 0) a.gauntlet.weeks[i] = W; else a.gauntlet.weeks.push(W);
  } else if (W) a.gauntlet = {weeks: [W]};
  if (td.race?.rows?.length) { a.race = td.race; a.live.race = true; }
  if (td.players_current && a.players) { a.players.current = td.players_current; a.live.players = true; }
  if (td.week_copy?.zingers?.length) { a.recap = {...(a.recap || {}), ...td.week_copy}; a.live.copy = true; }
}

// Season in chains: blur the sample paper behind a lock card until real data lands.
function lockdown() {
  if (document.body.classList.contains("season-locked")) return;
  document.body.classList.add("season-locked");
  $("dl1").textContent = new Date().toLocaleDateString("en-US", {weekday: "long", month: "short", day: "numeric"});
  $("dl2").textContent = "Tip-off";
  const cur = $("current"), stage = document.createElement("div");
  stage.className = "lock-stage";
  cur.parentNode.insertBefore(stage, cur);
  stage.appendChild(cur);
  cur.setAttribute("aria-hidden", "true");
  stage.insertAdjacentHTML("beforeend", `
    <i class="chain big c1" aria-hidden="true"></i><i class="chain big c2" aria-hidden="true"></i>
    <div class="lock-card" role="region" aria-label="Current season locked">
      <div class="lock-badge">${LOCK_SVG}</div>
      <span class="label">2026-27 season</span>
      <h2>The Paper Is in Chains Until Tip-Off</h2>
      <p>The new season tips off tonight. The first edition drops the morning after real box scores land, and the receipts start piling up the same day.</p>
      <p class="lock-kicker">Twelve managers. Eleven categories. Zero excuses. Put your picks in writing before Sunday night.</p>
      <div class="lock-cta"><a class="btn red" href="predict.html">File Your Picks</a><a class="btn" href="season.html#2025">Relive 2025-26</a><a class="btn" href="season.html#2024">Relive 2024-25</a><a class="btn" href="history.html">League history</a></div>
    </div>`);
}

// Trade Block on This Week: only when somebody is actually selling.
function blockCard(){
  getJSON("data/polls.json").then(c => c.endpoint && getJSON(c.endpoint + "?block=1").then(s => {
    const L = s.listings || [], M = Object.fromEntries((c.managers || []).map(m => [m.id, m.name]));
    if (!L.length) return;
    $("tb-card").hidden = false;
    $("tb-list").innerHTML = L.slice(0, 6).map(x => `<div class="tb-row"><mark>${esc(x.player)}</mark><span>Shopped by <b>${esc(M[x.who] || x.who)}</b>${x.note ? `. Wants: ${esc(x.note)}` : ""}</span></div>`).join("");
  })).catch(() => {});
}

// Players tab: The Fifty (season), this week's top 10 and who is punting what. Data: top50.json.
function fifty(){
  const VIEWS = ["season", "week", "punts"];
  const view = v => { VIEWS.forEach(x => $("pv-" + x).hidden = x !== v); document.querySelectorAll("#pv .chip").forEach(c => c.classList.toggle("on", c.dataset.v === v)); };
  $("pv").addEventListener("click", e => { const b = e.target.closest("[data-v]"); if (b) { view(b.dataset.v); gc.once("players/" + b.dataset.v); } });
  let T, CAT = {}, WHO = "all", DISP = {};
  const nm = tk => esc(T.team_names[tk]?.name || tk), mgr = tk => esc(DISP[tk.split(".t.").pop()] || T.team_names[tk]?.manager || ""), cn = id => esc(CAT[id]?.name || id);
  const tone = v => v >= 50 ? "hi" : v >= 25 ? "mid" : "lo", mine = tk => MYID != null && tk.endsWith(".t." + MYID);
  getJSON("data/polls.json").then(c => {
      const byId = Object.fromEntries((c.managers || []).map(m => [m.id, m.name]));
      Object.entries(c.rosters?.teams || {}).forEach(([mid, r]) => { if (byId[mid]) DISP[r.team_id] = byId[mid]; });
    }).catch(() => {})
    .then(() => getJSON("data/top50.json")).then(t => { T = t; draw(); })
    .catch(e => { console.error(e); $("rows").innerHTML = `<tr><td colspan="6" class="empty">The Fifty opens once the first games are in.</td></tr>`; });

  function draw(){
    T.cats.forEach(c => CAT[c.id] = c);
    const thru = new Date(T.date + "T12:00:00").toLocaleDateString("en-US", {weekday: "short", month: "short", day: "numeric"});
    $("tp-sub").textContent = `Season value through ${thru}, 0 to 100, counting only the categories his manager is still trying to win.`;
    $("tp-rule").textContent = `Season totals through ${thru}: ${T.rule}.`;
    const S = Object.entries(T.strategies).sort((a, b) => mine(b[0]) - mine(a[0]) || b[1].punts.length - a[1].punts.length);
    $("strat").innerHTML = S.map(([tk, s]) => `<div class="st-punt${mine(tk) ? " me" : ""}"><span><b>${nm(tk)}</b><small>${mgr(tk)}</small></span><span class="st-pc">${s.punts.length ? s.punts.map(c => `<i>${cn(c)}</i>`).join("") : `<small>Fighting for everything</small>`}</span></div>`).join("");
    const teams = Object.keys(T.team_names).sort((a, b) => mine(b) - mine(a) || (T.team_names[a].name || "").localeCompare(T.team_names[b].name || ""));
    $("who").innerHTML = `<option value="all">The Fifty: whole league</option>` + teams.map(tk => `<option value="${tk}">${nm(tk)} (${mgr(tk)})</option>`).join("");
    rows();
  }
  function rows(){
    const own = WHO !== "all", list = own ? T.players.concat(T.rest || []).filter(r => r.team === WHO) : T.players;
    $("rows").innerHTML = list.map(r => {
      const gain = r.gain >= 1 ? `<small class="tp-gain up">+${r.gain} from punt</small>` : r.gain <= -1 ? `<small class="tp-gain dn">${r.gain} from punt</small>` : "";
      const best = r.best.map(c => `<span class="chip g">${cn(c)}</span>`).join("");
      return `<tr class="${mine(r.team) ? "me" : ""}"><td class="rk num">${r.rank ?? "–"}</td>
        <td class="tm"><mark>${esc(r.name)}</mark><small>${own ? "" : `<b>${nm(r.team)}</b> · `}${esc(r.nba || "")} · ${r.games} gp</small><span class="tp-cats">${best}</span></td>
        <td class="tp-v"><div class="odds"><div class="bar"><i class="${tone(r.score)}" style="width:${Math.max(2, r.score)}%"></i></div><b class="num">${r.score.toFixed(0)}</b></div>${gain}</td>
        <td class="num r muted wide">${r.full.toFixed(0)}</td></tr>`;
    }).join("") || `<tr><td colspan="4" class="empty">No lines yet.</td></tr>`;
    $("tp-foot").textContent = `${own ? `${list.length} players, ranked among ${T.pool} rostered league-wide.` : `Top 50 of ${T.pool} rostered players.`} Games count only while he sat on a league roster; under ${T.min_games} is unranked. 3PT% is left out: Yahoo's daily lines don't carry 3-point attempts.`;
  }
  $("who").addEventListener("change", e => { WHO = e.target.value; gc.once("top/manager"); rows(); });
}

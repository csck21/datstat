import { useEffect, useState, useCallback, useRef } from 'react';

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

const TEAM_IDS = {
  LAL: 1610612747, UTA: 1610612762, BOS: 1610612738, NYK: 1610612752, MIL: 1610612749, ATL: 1610612737,
  PHI: 1610612755, MIA: 1610612748, GSW: 1610612744, PHX: 1610612756, DAL: 1610612742, DEN: 1610612743,
  IND: 1610612754, BKN: 1610612751, ORL: 1610612753, TOR: 1610612761, MIN: 1610612750, LAC: 1610612746,
  OKC: 1610612760, DET: 1610612765, MEM: 1610612763, SAC: 1610612758, CHA: 1610612766, CLE: 1610612739,
  CHI: 1610612741, HOU: 1610612745, NOP: 1610612740, SAS: 1610612759, POR: 1610612757, WAS: 1610612764,
};
const ESPN_SLUG = { GSW: 'gs', NYK: 'ny', NOP: 'no', SAS: 'sa', UTA: 'utah', WAS: 'wsh' };

const getJSON = (path) =>
  fetch(`${API}${path}`).then((res) => {
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  });

const formatStart = (iso) => {
  if (!iso) return "";
  const d = new Date(iso);
  return isNaN(d) ? "" : d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
};
const fmtML = (v) => (v === null || v === undefined ? "–" : v > 0 ? `+${v}` : `${v}`);
const pct = (p) => (p === null || p === undefined ? "–" : `${Math.round(p * 100)}%`);

// ---------------------------------------------------------------------------
// Global CSS: number-tick animations + ambient glow
// ---------------------------------------------------------------------------
const GLOBAL_CSS = `
@keyframes dsRollUp   { 0%{transform:translateY(70%);opacity:0;filter:blur(3px);color:#34d399;text-shadow:0 0 18px #34d399}
                        55%{color:#34d399;text-shadow:0 0 14px rgba(52,211,153,.7)} 100%{transform:none;opacity:1;filter:none} }
@keyframes dsRollDown { 0%{transform:translateY(-70%);opacity:0;filter:blur(3px);color:#f87171;text-shadow:0 0 18px #f87171}
                        55%{color:#f87171;text-shadow:0 0 14px rgba(248,113,113,.7)} 100%{transform:none;opacity:1;filter:none} }
@keyframes dsRise     { from{transform:scaleY(0)} to{transform:scaleY(1)} }
@keyframes dsPing     { 0%{box-shadow:0 0 0 0 rgba(52,211,153,.6)} 100%{box-shadow:0 0 0 8px rgba(52,211,153,0)} }
.ds-roll-up   { animation: dsRollUp .7s cubic-bezier(.2,.8,.2,1); }
.ds-roll-down { animation: dsRollDown .7s cubic-bezier(.2,.8,.2,1); }
.ds-bar       { transform-origin: bottom; animation: dsRise .6s cubic-bezier(.2,.8,.2,1) both; }
.ds-oncourt   { animation: dsPing 1.6s infinite; }
.ds-glow      { background-color:#05070a;
   background-image:
   radial-gradient(900px 360px at 12% -8%, rgba(59,130,246,.14), transparent 60%),
   radial-gradient(700px 320px at 95% 0%, rgba(168,85,247,.10), transparent 60%); }
@keyframes dsSlide { from{opacity:0;transform:translateY(-10px);background:rgba(59,130,246,.18)} to{opacity:1;transform:none} }
.ds-slide     { animation: dsSlide .8s cubic-bezier(.2,.8,.2,1); }
html, body, #root { background-color:#05070a; color-scheme:dark; }
select, input { color-scheme:dark; }
@media (prefers-reduced-motion: reduce){ .ds-roll-up,.ds-roll-down,.ds-bar,.ds-oncourt,.ds-slide{animation:none} }
`;

// A number that rolls + glows when it changes (green = up, red = down)
function Tick({ value, className = "" }) {
  const prev = useRef(value);
  const [anim, setAnim] = useState({ k: 0, dir: 0 });
  useEffect(() => {
    if (prev.current !== value && prev.current !== undefined) {
      setAnim((a) => ({ k: a.k + 1, dir: Number(value) >= Number(prev.current) ? 1 : -1 }));
    }
    prev.current = value;
  }, [value]);
  return (
    <span key={anim.k} className={`inline-block tabular-nums ${anim.k ? (anim.dir > 0 ? "ds-roll-up" : "ds-roll-down") : ""} ${className}`}>
      {value}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Logos / headshots (with fallbacks)
// ---------------------------------------------------------------------------
function TeamLogo({ abbr, className = "h-6 w-6" }) {
  const [stage, setStage] = useState(0);
  useEffect(() => setStage(0), [abbr]);
  if (!abbr) return <span className={`${className} inline-block`} />;
  const slug = ESPN_SLUG[abbr] || abbr.toLowerCase();
  const src =
    stage === 0 ? `https://a.espncdn.com/i/teamlogos/nba/500-dark/${slug}.png`
    : stage === 1 && TEAM_IDS[abbr] ? `https://cdn.nba.com/logos/nba/${TEAM_IDS[abbr]}/global/L/logo.svg`
    : null;
  if (!src) {
    return <span className={`${className} inline-flex items-center justify-center rounded-full bg-white/10 text-[8px] font-black text-slate-300`}>{abbr}</span>;
  }
  return <img src={src} onError={() => setStage((s) => s + 1)} className={`${className} object-contain`} alt={abbr} />;
}

function Headshot({ id, espnId, className = "h-8 w-8" }) {
  const [stage, setStage] = useState(0);
  useEffect(() => setStage(0), [id, espnId]);
  const srcs = [];
  if (id && id !== "0") srcs.push(`https://cdn.nba.com/headshots/nba/latest/1040x760/${id}.png`);
  if (espnId) srcs.push(`https://a.espncdn.com/i/headshots/nba/players/full/${espnId}.png`);
  const src = srcs[stage];
  if (!src) return <span className={`${className} inline-block rounded-full bg-slate-800 shrink-0`} />;
  return <img src={src} onError={() => setStage((s) => s + 1)} className={`${className} rounded-full object-cover bg-slate-800 shrink-0`} alt="" />;
}

// ---------------------------------------------------------------------------
// Small UI atoms
// ---------------------------------------------------------------------------
const STATUS_STYLE = {
  Active: "bg-emerald-500/10 text-emerald-400 border-emerald-500/20",
  Questionable: "bg-amber-500/10 text-amber-400 border-amber-500/20",
  Injured: "bg-red-500/10 text-red-400 border-red-500/20",
};
function StatusBadge({ status, detail }) {
  if (!status) return null;
  return (
    <span title={detail || status} className={`px-1.5 py-0.5 rounded-md border text-[9px] font-bold uppercase tracking-wider ${STATUS_STYLE[status] || STATUS_STYLE.Active}`}>
      {status}
    </span>
  );
}
function OnCourt() {
  return (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-emerald-500/15 text-emerald-300 text-[9px] font-black uppercase tracking-wider">
      <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 ds-oncourt" /> On court
    </span>
  );
}
const Panel = ({ className = "", children }) => (
  <div className={`rounded-3xl border border-white/[0.06] bg-slate-950/50 backdrop-blur-2xl shadow-2xl ${className}`}>{children}</div>
);
const Label = ({ children, className = "" }) => (
  <p className={`text-[10px] font-bold text-slate-500 uppercase tracking-widest ${className}`}>{children}</p>
);

// ---------------------------------------------------------------------------
// Charts
// ---------------------------------------------------------------------------
// Game-by-game bars (like a classic bar chart): one bar per game, with projection / market reference lines
function GameBars({ games, stat, projection, marketLine, height = 170 }) {
  const data = [...games].reverse();                  // oldest -> newest
  if (!data.length) return <p className="text-xs text-slate-600 py-6 text-center">No games to chart.</p>;
  const vals = data.map((g) => g[stat]);
  const top = Math.max(1, ...vals, projection || 0, marketLine || 0) * 1.18;
  const ref = marketLine ?? projection;
  const hit = ref !== undefined && ref !== null ? vals.filter((v) => v > ref).length : null;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => Math.round(top * t));
  return (
    <div>
      <div className="relative pl-8">
        <div className="relative" style={{ height }}>
          {ticks.map((t) => (
            <div key={t} className="absolute left-0 right-0 border-t border-white/[0.06]" style={{ bottom: `${(t / top) * 100}%` }}>
              <span className="absolute -left-8 -translate-y-1/2 w-6 text-right text-[9px] text-slate-600">{t}</span>
            </div>
          ))}
          <div className="absolute inset-0 flex items-end gap-1.5 px-1">
            {data.map((g, i) => {
              const over = ref !== undefined && ref !== null ? g[stat] > ref : true;
              return (
                <div key={i} className="flex-1 h-full flex flex-col justify-end items-center min-w-0" title={`${g.date} ${g.matchup}: ${g[stat]} ${stat.toUpperCase()}`}>
                  <span className="text-[10px] font-black text-slate-300 mb-0.5">{g[stat]}</span>
                  <div
                    className={`ds-bar w-full max-w-[34px] rounded-t-md border border-black/40 ${over ? "bg-gradient-to-t from-emerald-600 to-emerald-300" : "bg-gradient-to-t from-slate-700 to-slate-500"}`}
                    style={{ height: `${(g[stat] / top) * 100}%`, animationDelay: `${i * 35}ms` }}
                  />
                </div>
              );
            })}
          </div>
          {projection !== undefined && projection !== null && (
            <div className="absolute left-0 right-0 border-t-2 border-dashed border-blue-400/80 pointer-events-none" style={{ bottom: `${(projection / top) * 100}%` }}>
              <span className="absolute right-0 -translate-y-full text-[9px] font-black text-blue-300 bg-[#090d16]/80 px-1 rounded">Proj {projection}</span>
            </div>
          )}
          {marketLine !== undefined && marketLine !== null && (
            <div className="absolute left-0 right-0 border-t-2 border-dashed border-amber-400/80 pointer-events-none" style={{ bottom: `${(marketLine / top) * 100}%` }}>
              <span className="absolute left-0 -translate-y-full text-[9px] font-black text-amber-300 bg-[#090d16]/80 px-1 rounded">Market {marketLine}</span>
            </div>
          )}
        </div>
        <div className="flex gap-1.5 px-1 mt-2">
          {data.map((g, i) => (
            <div key={i} className="flex-1 min-w-0 text-center">
              <p className="text-[9px] font-bold text-slate-400 truncate">{g.home === false ? "@" : g.home === true ? "vs" : ""}{g.opp}</p>
              <p className="text-[8px] text-slate-600">{g.short}</p>
              {g.win !== null && <span className={`inline-block h-1 w-1 rounded-full mt-0.5 ${g.win ? "bg-emerald-400" : "bg-red-400"}`} />}
            </div>
          ))}
        </div>
      </div>
      {hit !== null && (
        <p className="mt-3 text-[11px] text-slate-500">
          Cleared the {marketLine !== undefined && marketLine !== null ? "market line" : "projection"} ({ref}) in <strong className="text-slate-300">{hit} of {vals.length}</strong> games
        </p>
      )}
    </div>
  );
}

function Sparkline({ history, className = "w-28 h-8" }) {
  if (!history || history.length < 2) return <span className="text-[10px] text-slate-600">no movement yet</span>;
  const ys = history.map((h) => h.line);
  const lo = Math.min(...ys), hi = Math.max(...ys), span = hi - lo || 1;
  const pts = ys.map((y, i) => `${(i / (ys.length - 1)) * 100},${100 - ((y - lo) / span) * 80 - 10}`).join(" ");
  const up = ys[ys.length - 1] >= ys[0];
  return (
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" className={className}>
      <polyline points={pts} fill="none" stroke={up ? "#34d399" : "#f87171"} strokeWidth="4" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
    </svg>
  );
}

function ProbBar({ away, home, awayLabel, homeLabel }) {
  return (
    <div>
      <div className="flex justify-between text-xs font-black mb-1.5">
        <span>{awayLabel} <span className="text-blue-300"><Tick value={pct(away)} /></span></span>
        <span><span className="text-purple-300"><Tick value={pct(home)} /></span> {homeLabel}</span>
      </div>
      <div className="h-2.5 rounded-full bg-white/5 overflow-hidden flex">
        <div className="h-full bg-gradient-to-r from-blue-600 to-blue-400 transition-all duration-700" style={{ width: `${(away || 0) * 100}%` }} />
        <div className="h-full bg-gradient-to-r from-purple-400 to-purple-600 transition-all duration-700" style={{ width: `${(home || 0) * 100}%` }} />
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Roster list (status + on-court)
// ---------------------------------------------------------------------------
function RosterList({ team, roster, onPick, activeId, isOn }) {
  const players = roster?.players || [];
  const out = players.filter((p) => p.status === "Injured").length;
  const gtd = players.filter((p) => p.status === "Questionable").length;
  const onCt = isOn ? players.filter((p) => isOn(p)) : [];
  return (
    <div>
      <h4 className="text-xs font-bold text-slate-400 mb-3 border-b border-white/5 pb-2 uppercase tracking-wider flex items-center gap-2">
        <TeamLogo abbr={team} className="h-5 w-5" />
        <span>{team}</span>
        <span className="ml-auto flex items-center gap-2 normal-case tracking-normal text-[10px] font-semibold">
          {gtd > 0 && <span className="text-amber-400">{gtd} questionable</span>}
          {out > 0 && <span className="text-red-400">{out} out</span>}
          <span className="text-slate-600">{players.length} players</span>
        </span>
      </h4>
      {onCt.length > 0 && (
        <div className="mb-3 rounded-xl border border-emerald-500/20 bg-emerald-500/5 px-3 py-2 flex flex-wrap items-center gap-x-3 gap-y-1">
          <OnCourt />
          {onCt.map((p) => <span key={p.key || p.id} className="text-[11px] font-bold text-emerald-200">{p.name.split(" ").slice(-1)[0]}</span>)}
        </div>
      )}
      {players.length === 0 && <p className="text-xs text-slate-600 py-2">No roster found for {team}. Check <code>/api/health</code>.</p>}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        {players.map((p) => {
          const clickable = !!p.id;
          const on = isOn && isOn(p);
          return (
            <button
              key={p.key || p.id || p.name}
              onClick={() => clickable && onPick(p)}
              title={clickable ? "Open prediction" : "No game history in your dataset"}
              className={`flex items-center gap-3 p-2.5 rounded-xl text-left transition-all border ${
                on ? "border-emerald-500/40 bg-emerald-500/5" : activeId === p.id && p.id ? "bg-blue-600/15 border-blue-500/40" : "bg-white/[0.02] border-white/5 hover:bg-white/[0.06] hover:border-white/15"
              } ${clickable ? "cursor-pointer" : "opacity-50 cursor-default"} ${p.status === "Injured" ? "opacity-70" : ""}`}
            >
              <Headshot id={p.id} espnId={p.espn_id} className="h-9 w-9" />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-bold truncate">{p.name}</p>
                <p className="text-[10px] text-slate-500 font-semibold">
                  {clickable ? `${p.ppg} pts · ${p.rpg} reb · ${p.apg} ast` : "No history in dataset"}
                </p>
              </div>
              <div className="flex flex-col items-end gap-1">
                {on && <OnCourt />}
                <StatusBadge status={p.status} detail={p.status_detail} />
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Box score table
// ---------------------------------------------------------------------------
function BoxTable({ team, onPickPlayer, isOn }) {
  if (!team) return null;
  const cols = ["MIN", "PTS", "REB", "AST", "STL", "BLK", "TO", "FG", "3PT", "FT", "+/-"];
  return (
    <div className="overflow-x-auto rounded-2xl border border-white/5 bg-white/[0.02]">
      <table className="w-full text-xs whitespace-nowrap">
        <thead>
          <tr className="text-[10px] uppercase tracking-widest text-slate-500 border-b border-white/5">
            <th className="text-left font-bold px-4 py-3 sticky left-0 bg-[#0c111b]">Player</th>
            {cols.map((c) => <th key={c} className="font-bold px-2.5 py-3 text-right">{c}</th>)}
          </tr>
        </thead>
        <tbody>
          {team.players.map((p, idx) => {
            const clickable = !!p.id;
            const on = isOn && isOn(p);
            return (
              <tr
                key={`${p.espn_id}-${idx}`}
                onClick={() => clickable && onPickPlayer(p, team.abbr)}
                title={clickable ? "View projection" : "Not in your dataset yet"}
                className={`border-b border-white/[0.03] last:border-0 transition-all ${on ? "bg-emerald-500/[0.06]" : ""} ${clickable ? "cursor-pointer hover:bg-blue-600/10" : "opacity-70"}`}
              >
                <td className="px-4 py-2.5 sticky left-0 bg-[#0c111b]">
                  <div className="flex items-center gap-2.5">
                    <Headshot id={p.id} espnId={p.espn_id} className="h-7 w-7" />
                    <div className="min-w-0">
                      <p className={`font-bold flex items-center gap-1.5 ${p.starter ? "text-white" : "text-slate-300"}`}>
                        {p.name}
                        {p.pos && <span className="text-[10px] font-semibold text-slate-500">{p.pos}</span>}
                        {on && <OnCourt />}
                      </p>
                      {p.dnp && <p className="text-[10px] text-slate-500">DNP{p.reason ? ` · ${p.reason}` : ""}</p>}
                    </div>
                  </div>
                </td>
                {p.dnp ? (
                  <td colSpan={cols.length} className="px-2.5 text-right text-slate-600">—</td>
                ) : (
                  <>
                    <td className="px-2.5 text-right text-slate-400">{p.min}</td>
                    <td className="px-2.5 text-right font-black text-white"><Tick value={p.pts} /></td>
                    <td className="px-2.5 text-right"><Tick value={p.reb} /></td>
                    <td className="px-2.5 text-right"><Tick value={p.ast} /></td>
                    <td className="px-2.5 text-right text-slate-400">{p.stl}</td>
                    <td className="px-2.5 text-right text-slate-400">{p.blk}</td>
                    <td className="px-2.5 text-right text-slate-400">{p.tov}</td>
                    <td className="px-2.5 text-right text-slate-300">{p.fg}</td>
                    <td className="px-2.5 text-right text-slate-300">{p.fg3}</td>
                    <td className="px-2.5 text-right text-slate-300">{p.ft}</td>
                    <td className={`px-2.5 text-right ${String(p.pm).startsWith("-") ? "text-red-400" : "text-emerald-400"}`}>{p.pm || "—"}</td>
                  </>
                )}
              </tr>
            );
          })}
          {team.totals && (
            <tr className="border-t border-white/10 text-slate-300 font-bold">
              <td className="px-4 py-2.5 sticky left-0 bg-[#0c111b] uppercase text-[10px] tracking-widest text-slate-500">Team</td>
              <td className="px-2.5 text-right" />
              <td className="px-2.5 text-right text-white">{team.totals.pts}</td>
              <td className="px-2.5 text-right">{team.totals.reb}</td>
              <td className="px-2.5 text-right">{team.totals.ast}</td>
              <td colSpan={3} />
              <td className="px-2.5 text-right">{team.totals.fg}</td>
              <td className="px-2.5 text-right">{team.totals.fg3}</td>
              <td className="px-2.5 text-right">{team.totals.ft}</td>
              <td />
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Projection pieces
// ---------------------------------------------------------------------------
const sumStat = (pr, key) => +(pr.pts[key] + pr.reb[key] + pr.ast[key]).toFixed(1);

function Delta({ pred, base, label = "L10" }) {
  const d = +(pred - base).toFixed(1);
  if (!d) return <span className="text-[10px] font-bold text-slate-500">even with {label}</span>;
  return <span className={`text-[10px] font-bold ${d > 0 ? "text-emerald-400" : "text-red-400"}`}>{d > 0 ? "▲" : "▼"} {Math.abs(d)} vs {label}</span>;
}

function StatCard({ label, value, base, color, active, onClick }) {
  return (
    <button onClick={onClick} className={`text-left rounded-2xl border p-4 transition-all ${active ? "border-blue-500/60 bg-blue-600/10" : "border-white/5 bg-white/[0.02] hover:bg-white/[0.05]"} ${onClick ? "cursor-pointer" : "cursor-default"}`}>
      <Label>{label}</Label>
      <p className={`text-3xl font-black mt-1 ${color}`}><Tick value={value} /></p>
      {base !== undefined && (
        <div className="mt-1 flex flex-col">
          <span className="text-[10px] text-slate-500">L10 avg {base}</span>
          <Delta pred={value} base={base} />
        </div>
      )}
    </button>
  );
}

function Breakdown({ player, stat }) {
  const b = player.breakdown, p = player.projections[stat];
  const pill = (t, tone = "slate") => <span className={`px-2 py-1 rounded-lg text-[11px] font-bold ${tone === "blue" ? "bg-blue-500/10 text-blue-300" : tone === "amber" ? "bg-amber-500/10 text-amber-300" : tone === "emerald" ? "bg-emerald-500/10 text-emerald-300" : "bg-white/5 text-slate-300"}`}>{t}</span>;
  const dm = b.def_mult[stat];
  const opp = b.opp;
  return (
    <div className="rounded-2xl border border-white/5 bg-white/[0.02] p-4 space-y-3">
      <Label>How this {stat.toUpperCase()} number is built</Label>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {pill(`L10 avg ${p.last10}`)}
        <span className="text-slate-600">+</span>
        {p.vs !== null && p.vs !== undefined
          ? pill(`vs ${player.opponent}: ${p.vs} (${b.h2h_games} gm, ${Math.round(b.h2h_weight * 100)}% weight)`, "blue")
          : pill(`no games vs ${player.opponent} yet`)}
        <span className="text-slate-600">×</span>
        {pill(`${player.opponent} defense ${dm > 1 ? "+" : ""}${((dm - 1) * 100).toFixed(1)}%`, dm > 1.01 ? "emerald" : dm < 0.99 ? "amber" : "slate")}
        <span className="text-slate-600">×</span>
        {pill(`pace/heat ${b.heat_mult > 1 ? "+" : ""}${((b.heat_mult - 1) * 100).toFixed(1)}%`)}
        {p.ml !== null && p.ml !== undefined && (
          <>
            <span className="text-slate-600">⇄</span>
            {pill(`ML model ${p.ml} (${Math.round(b.ml_weight * 100)}% blend)`, "blue")}
          </>
        )}
        <span className="text-slate-600">=</span>
        <span className="px-2.5 py-1 rounded-lg bg-blue-600 text-white text-[11px] font-black">{p.pred}</span>
      </div>
      {opp && (
        <p className="text-[11px] text-slate-500">
          {opp.abbr} lately: <strong className="text-slate-300">{opp.record_l10}</strong> L10 ·{" "}
          <span className={opp.heat === "hot" ? "text-orange-400 font-bold" : opp.heat === "cold" ? "text-sky-400 font-bold" : "text-slate-400 font-bold"}>
            {opp.heat === "hot" ? "🔥 heating up" : opp.heat === "cold" ? "🧊 cooling off" : "steady"}
          </span>{" "}
          · allow {opp.allowed_pts} pts/gm{opp.def_rank ? ` (defense rank #${opp.def_rank})` : ""}
        </p>
      )}
    </div>
  );
}

function MarketCard({ market, player, stat }) {
  if (!market) return <div className="rounded-2xl border border-white/5 bg-white/[0.02] p-4 text-xs text-slate-500 animate-pulse">Checking the market…</div>;
  if (!market.available) {
    const msg = {
      no_api_key: <>Market lines are off. Get a free key at <strong>the-odds-api.com</strong>, then start the backend with <code className="bg-white/10 px-1 rounded">ODDS_API_KEY=yourkey</code>.</>,
      no_event: "No sportsbook has this game posted yet.",
      player_not_listed: "Books haven't posted props for this player yet.",
      no_props: "Props aren't available for this game yet.",
    }[market.reason] || "Market unavailable right now.";
    return <div className="rounded-2xl border border-dashed border-white/10 p-4 text-xs text-slate-500"><Label className="mb-1">Market</Label>{msg}</div>;
  }
  const m = market.lines[stat];
  const mine = player.projections[stat].pred;
  if (!m) return <div className="rounded-2xl border border-dashed border-white/10 p-4 text-xs text-slate-500"><Label className="mb-1">Market</Label>No {stat.toUpperCase()} line posted for this player.</div>;
  const diff = +(mine - m.line).toFixed(1);
  const lean = diff > 0 ? "OVER" : diff < 0 ? "UNDER" : "PUSH";
  const modelOver = m.model_p_over;
  const agree = modelOver !== null && modelOver !== undefined && m.p_over !== null && m.p_over !== undefined && ((modelOver > 0.5) === (m.p_over > 0.5) || Math.abs(modelOver - 0.5) < 0.03);
  return (
    <div className="rounded-2xl border border-amber-500/20 bg-amber-500/[0.04] p-4 space-y-3">
      <div className="flex items-center justify-between">
        <Label className="text-amber-400/80">Market · {stat.toUpperCase()}</Label>
        <span className="text-[10px] text-slate-500">{m.book}</span>
      </div>
      <div className="flex items-end justify-between gap-4">
        <div>
          <p className="text-4xl font-black text-amber-300 leading-none"><Tick value={m.line} /></p>
          <p className="text-[10px] text-slate-500 mt-1">
            Over {fmtML(m.over)} · Under {fmtML(m.under)}
          </p>
        </div>
        <div className="text-right">
          <Sparkline history={m.history} />
          <p className={`text-[10px] font-bold ${m.move > 0 ? "text-emerald-400" : m.move < 0 ? "text-red-400" : "text-slate-500"}`}>
            {m.move === 0 ? "line hasn't moved" : `${m.move > 0 ? "▲" : "▼"} ${Math.abs(m.move)} since ${m.open}`}
          </p>
        </div>
      </div>
      <div className="grid grid-cols-3 gap-2 text-center">
        <div className="rounded-xl bg-white/5 p-2"><Label>Our line</Label><p className="text-lg font-black text-blue-300">{mine}</p></div>
        <div className="rounded-xl bg-white/5 p-2"><Label>Lean</Label><p className={`text-lg font-black ${lean === "OVER" ? "text-emerald-400" : lean === "UNDER" ? "text-red-400" : "text-slate-400"}`}>{lean}</p></div>
        <div className="rounded-xl bg-white/5 p-2"><Label>Edge</Label><p className={`text-lg font-black ${m.edge > 0.03 ? "text-emerald-400" : m.edge < -0.03 ? "text-red-400" : "text-slate-400"}`}>{m.edge !== null && m.edge !== undefined ? `${m.edge > 0 ? "+" : ""}${(m.edge * 100).toFixed(1)}%` : "–"}</p></div>
      </div>
      <p className="text-[11px] text-slate-400">
        Market implies <strong className="text-slate-200">{pct(m.p_over)}</strong> over · our model says <strong className="text-slate-200">{pct(modelOver)}</strong>.{" "}
        <span className={agree ? "text-emerald-400 font-bold" : "text-amber-400 font-bold"}>{agree ? "We agree with the market." : "We disagree with the market."}</span>
      </p>
      {m.books?.length > 1 && (
        <div className="flex flex-wrap gap-1.5">
          {m.books.map((b, i) => <span key={i} className="px-2 py-0.5 rounded-md bg-white/5 text-[10px] font-semibold text-slate-400">{b.book} {b.line}</span>)}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Game simulation modal
// ---------------------------------------------------------------------------
function SimModal({ game, onClose, onPickPlayer }) {
  const [sim, setSim] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    let dead = false;
    const o = game.odds || {};
    const q = `away=${game.away_team}&home=${game.home_team}&n=3000${o.home_spread != null ? `&home_spread=${o.home_spread}` : ""}${o.total != null ? `&total=${o.total}` : ""}`;
    getJSON(`/simulate?${q}`).then((d) => { if (!dead) d.error ? setErr(d.error) : setSim(d); }).catch(() => !dead && setErr("Couldn't reach the backend."));
    return () => { dead = true; };
  }, [game]);
  const maxP = sim ? Math.max(...sim.hist.probs) : 1;
  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4 bg-black/80 backdrop-blur-xl" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()} className="w-full max-w-3xl max-h-[90vh] overflow-y-auto rounded-3xl border border-white/10 bg-[#090d16] p-6 shadow-2xl">
        <div className="flex items-center justify-between mb-5">
          <div>
            <h3 className="text-lg font-black tracking-wide flex items-center gap-2"><TeamLogo abbr={game.away_team} className="h-6 w-6" /> {game.away_team} <span className="text-slate-600">@</span> {game.home_team} <TeamLogo abbr={game.home_team} className="h-6 w-6" /></h3>
            <p className="text-[11px] text-slate-500">Monte Carlo simulation · 3,000 games · player projections, injuries and minutes, calibrated to real NBA volatility</p>
          </div>
          <button onClick={onClose} className="rounded-full bg-white/5 border border-white/10 h-8 w-8 text-xs font-bold hover:bg-white/10">✕</button>
        </div>
        {err && <p className="rounded-xl border border-red-500/20 bg-red-500/5 px-4 py-3 text-xs text-red-400">⚠️ {err}</p>}
        {!sim && !err && <p className="text-sm text-slate-500 py-16 text-center animate-pulse">Simulating 3,000 games…</p>}
        {sim && (
          <div className="space-y-4">
            <div className="rounded-2xl border border-white/5 bg-white/[0.02] p-5 space-y-5">
              <ProbBar away={sim.win_prob.away} home={sim.win_prob.home} awayLabel={sim.away.abbr} homeLabel={sim.home.abbr} />
              <div className="grid grid-cols-3 text-center">
                <div><Label>{sim.away.abbr}</Label><p className="text-3xl font-black text-blue-300">{sim.away.mean}</p><p className="text-[10px] text-slate-600">{sim.away.p10}–{sim.away.p90}</p></div>
                <div><Label>Projected total</Label><p className="text-3xl font-black">{sim.total.mean}</p><p className="text-[10px] text-slate-600">{sim.total.p10}–{sim.total.p90}</p></div>
                <div><Label>{sim.home.abbr}</Label><p className="text-3xl font-black text-purple-300">{sim.home.mean}</p><p className="text-[10px] text-slate-600">{sim.home.p10}–{sim.home.p90}</p></div>
              </div>
            </div>
            {sim.calibration && <p className="text-[11px] text-slate-500 -mt-1">{sim.calibration.market_used ? `Blended with the market spread. Raw player-sum margin ${sim.calibration.raw_margin > 0 ? "+" : ""}${sim.calibration.raw_margin} → calibrated ${sim.calibration.final_margin > 0 ? "+" : ""}${sim.calibration.final_margin} for ${game.home_team}.` : `No market spread posted, so this is the model alone, pulled toward even. Raw margin ${sim.calibration.raw_margin > 0 ? "+" : ""}${sim.calibration.raw_margin} → ${sim.calibration.final_margin > 0 ? "+" : ""}${sim.calibration.final_margin} for ${game.home_team}.`}</p>}
            {sim.market && (
              <div className="grid grid-cols-2 gap-3">
                {sim.market.home_cover !== undefined && (
                  <div className="rounded-2xl border border-amber-500/20 bg-amber-500/[0.04] p-4">
                    <Label className="text-amber-400/80">Market spread {game.home_team} {sim.market.home_spread > 0 ? "+" : ""}{sim.market.home_spread}</Label>
                    <p className="text-2xl font-black mt-1">{pct(sim.market.home_cover)} <span className="text-xs text-slate-500 font-semibold">{game.home_team} covers</span></p>
                  </div>
                )}
                {sim.market.over !== undefined && (
                  <div className="rounded-2xl border border-amber-500/20 bg-amber-500/[0.04] p-4">
                    <Label className="text-amber-400/80">Market total {sim.market.total}</Label>
                    <p className="text-2xl font-black mt-1">{pct(sim.market.over)} <span className="text-xs text-slate-500 font-semibold">goes over</span></p>
                  </div>
                )}
              </div>
            )}
            <div className="rounded-2xl border border-white/5 bg-white/[0.02] p-4">
              <Label className="mb-3">Margin distribution ({sim.home.abbr} minus {sim.away.abbr})</Label>
              <div className="flex items-end gap-0.5 h-24">
                {sim.hist.probs.map((p, i) => (
                  <div key={i} className="flex-1 h-full flex items-end" title={`${sim.hist.edges[i]} to ${sim.hist.edges[i + 1]}: ${(p * 100).toFixed(1)}%`}>
                    <div className={`ds-bar w-full rounded-t-sm ${sim.hist.edges[i] >= 0 ? "bg-purple-500/80" : "bg-blue-500/80"}`} style={{ height: `${(p / maxP) * 100}%`, animationDelay: `${i * 20}ms` }} />
                  </div>
                ))}
              </div>
              <div className="flex justify-between text-[9px] text-slate-600 mt-1"><span>{sim.away.abbr} wins by 30</span><span>even</span><span>{sim.home.abbr} wins by 30</span></div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {["away", "home"].map((side) => (
                <div key={side} className="rounded-2xl border border-white/5 bg-white/[0.02] p-3">
                  <Label className="mb-2 flex items-center gap-1.5"><TeamLogo abbr={sim[side].abbr} className="h-4 w-4" /> {sim[side].abbr} simulated lines</Label>
                  {(sim.players[side] || []).map((p) => (
                    <button key={p.id} onClick={() => onPickPlayer(p, sim[side].abbr)} className="w-full flex items-center gap-2 py-1.5 text-xs hover:bg-white/5 rounded-lg px-1 text-left">
                      <Headshot id={p.id} className="h-6 w-6" />
                      <span className="flex-1 truncate font-bold">{p.name} {p.status !== "Active" && <StatusBadge status={p.status} />}</span>
                      <span className="font-black text-blue-300 w-14 text-right">{p.pts}<span className="text-[9px] text-slate-600 font-semibold"> pts</span></span>
                      <span className="text-slate-400 w-10 text-right">{p.reb}<span className="text-[9px] text-slate-600"> r</span></span>
                      <span className="text-slate-400 w-10 text-right">{p.ast}<span className="text-[9px] text-slate-600"> a</span></span>
                    </button>
                  ))}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Compare view
// ---------------------------------------------------------------------------
function CompareView({ players, onClose, onRemove }) {
  const [a, b] = players;
  const rows = [
    { label: "Minutes", get: (p) => p.projections.minutes },
    { label: "Points", get: (p) => p.projections.pts.pred, base: (p) => p.projections.pts.last10, color: "text-blue-400" },
    { label: "Rebounds", get: (p) => p.projections.reb.pred, base: (p) => p.projections.reb.last10, color: "text-purple-400" },
    { label: "Assists", get: (p) => p.projections.ast.pred, base: (p) => p.projections.ast.last10, color: "text-emerald-400" },
    { label: "Pts + Reb + Ast", get: (p) => sumStat(p.projections, "pred"), base: (p) => sumStat(p.projections, "last10"), color: "text-white" },
  ];
  const Side = ({ p, idx }) =>
    p ? (
      <div className="flex flex-col items-center text-center gap-2 min-w-0">
        <Headshot id={p.id} className="h-16 w-16" />
        <div className="min-w-0">
          <p className="font-black text-base truncate">{p.name}</p>
          <p className="text-[11px] font-semibold text-slate-400 flex items-center justify-center gap-1.5">
            <TeamLogo abbr={p.team} className="h-4 w-4" /> {p.team} <span className="text-slate-600">vs</span> <TeamLogo abbr={p.opponent} className="h-4 w-4" /> {p.opponent}
          </p>
        </div>
        <button onClick={() => onRemove(idx)} className="text-[10px] font-bold text-slate-500 hover:text-red-400">Remove</button>
      </div>
    ) : (
      <div className="flex items-center justify-center text-center text-xs text-slate-500 border border-dashed border-white/10 rounded-2xl p-4">Open another player and tap “Add to compare”.</div>
    );
  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-4 bg-black/80 backdrop-blur-xl" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()} className="w-full max-w-3xl max-h-[90vh] overflow-y-auto rounded-3xl border border-white/10 bg-[#090d16] p-6 shadow-2xl">
        <div className="flex items-center justify-between mb-5">
          <h3 className="text-lg font-black uppercase tracking-wider">Compare Players</h3>
          <button onClick={onClose} className="rounded-full bg-white/5 border border-white/10 h-8 w-8 text-xs font-bold hover:bg-white/10">✕</button>
        </div>
        <div className="grid grid-cols-[1fr_auto_1fr] gap-4 items-start mb-6">
          <Side p={a} idx={0} /><span className="text-xs font-bold text-slate-600 pt-6">VS</span><Side p={b} idx={1} />
        </div>
        {a && b && (
          <>
            <div className="space-y-2">
              {rows.map((r) => {
                const va = r.get(a), vb = r.get(b), top = Math.max(va, vb, 1);
                return (
                  <div key={r.label} className="rounded-2xl border border-white/5 bg-white/[0.02] p-4">
                    <Label className="text-center mb-2">{r.label}</Label>
                    <div className="grid grid-cols-2 gap-6">
                      {[[a, va, va > vb, "right"], [b, vb, vb > va, "left"]].map(([p, v, win, align], i) => (
                        <div key={i} className={align === "right" ? "text-right" : "text-left"}>
                          <p className={`text-2xl font-black ${win ? (r.color || "text-blue-400") : "text-slate-400"}`}>{v}</p>
                          <div className={`h-1 rounded-full bg-white/5 mt-1.5 overflow-hidden flex ${align === "right" ? "justify-end" : ""}`}>
                            <div className={`h-full rounded-full ${win ? "bg-blue-500" : "bg-slate-600"}`} style={{ width: `${(v / top) * 100}%` }} />
                          </div>
                          {r.base && <div className="mt-1"><Delta pred={v} base={r.base(p)} /></div>}
                        </div>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="mt-4 rounded-2xl border border-white/5 bg-white/[0.02] p-4">
              <Label className="text-center mb-3">Points, last 10 games</Label>
              <div className="grid grid-cols-2 gap-6">
                {[a, b].map((p) => <GameBars key={p.id} games={p.recentGames} stat="pts" projection={p.projections.pts.pred} height={100} />)}
              </div>
            </div>
          </>
        )}
        <p className="mt-4 text-[10px] text-slate-600 text-center">
          {players.every((p) => p.source === "blend") ? "Formula blended with your ML model" : "Formula projections (ML model offline)"}
        </p>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// App
// ---------------------------------------------------------------------------
// ---------------------------------------------------------------------------
// Play-by-play feed: who shot what, from where, assisted by who
// ---------------------------------------------------------------------------
const KIND_STYLE = {
  "3PT": "bg-purple-500/15 text-purple-300", "2PT": "bg-blue-500/15 text-blue-300", "FT": "bg-slate-500/20 text-slate-300",
  REB: "bg-amber-500/10 text-amber-300", TO: "bg-red-500/10 text-red-300", STL: "bg-red-500/10 text-red-300",
  BLK: "bg-orange-500/10 text-orange-300", FOUL: "bg-yellow-500/10 text-yellow-300", SUB: "bg-white/5 text-slate-400",
  TIMEOUT: "bg-white/5 text-slate-400", OTHER: "bg-white/5 text-slate-400",
};
function PlaySentence({ p }) {
  const B = ({ children }) => <strong className="text-white">{children}</strong>;
  if (p.kind === "3PT" || p.kind === "2PT" || p.kind === "FT") {
    const what = p.shot || (p.kind === "FT" ? "free throw" : p.kind === "3PT" ? "three" : "shot");
    return (
      <span className="text-slate-300">
        <B>{p.shooter || "Shot"}</B>{" "}
        <span className={p.made ? "text-emerald-400 font-bold" : "text-red-400 font-bold"}>{p.made ? "made" : "missed"}</span>{" "}
        {what}
        {p.assist && <span className="ml-2 inline-flex items-center rounded-md bg-emerald-500/10 px-1.5 py-0.5 text-[10px] font-bold text-emerald-300">AST {p.assist}</span>}
      </span>
    );
  }
  if (p.kind === "BLK") return <span className="text-slate-300"><B>{p.blocker || p.actor}</B> blocked <B>{p.shooter || "the shot"}</B>{p.style ? ` (${p.style}${p.distance ? `, ${p.distance} ft` : ""})` : ""}</span>;
  if (p.kind === "TO") return <span className="text-slate-300">{p.text}{p.stealer && <span className="ml-2 inline-flex rounded-md bg-red-500/10 px-1.5 py-0.5 text-[10px] font-bold text-red-300">STL {p.stealer}</span>}</span>;
  return <span className="text-slate-400">{p.text}</span>;
}

function PlayByPlay({ game, live }) {
  const [data, setData] = useState(null);
  const [filter, setFilter] = useState("all");
  const prevIds = useRef(null);

  useEffect(() => {
    let dead = false;
    prevIds.current = null;
    setData(null);
    const pull = () => getJSON(`/playbyplay?game_id=${game.id}&limit=150`)
      .then((d) => { if (!dead) setData(d); })
      .catch(() => { if (!dead) setData({ available: false, plays: [], reason: "unreachable" }); });
    pull();
    if (!live) return () => { dead = true; };
    const t = setInterval(pull, 8000);
    return () => { dead = true; clearInterval(t); };
  }, [game.id, live]);

  const plays = (data?.plays || []).filter((p) => filter === "all" || (filter === "scores" && p.scoring) || (filter === "threes" && p.kind === "3PT") || (filter === "assists" && p.assist));
  const fresh = (p) => prevIds.current && !prevIds.current.has(p.id);
  useEffect(() => { if (data?.plays) prevIds.current = new Set(data.plays.map((p) => p.id)); }, [data]);

  if (!data) return <p className="text-sm text-slate-500 py-10 text-center animate-pulse">Loading play-by-play…</p>;
  if (!data.available) {
    const msg = game.state === "pre" ? "Play-by-play starts at tip-off." : data.reason === "dataset_game" ? "Play-by-play isn't available for games that only exist in your dataset." : data.reason === "unreachable" ? "Couldn't reach ESPN for play-by-play." : "No plays yet.";
    return <p className="text-sm text-slate-500 py-10 text-center">{msg}</p>;
  }
  return (
    <div>
      <div className="flex flex-wrap items-center gap-1.5 mb-4">
        {[["all", "All plays"], ["scores", "Scores"], ["threes", "Threes"], ["assists", "Assisted"]].map(([k, l]) => (
          <button key={k} onClick={() => setFilter(k)} className={`px-3 py-1.5 rounded-full text-[11px] font-bold border transition-all ${filter === k ? "bg-blue-600/20 border-blue-500 text-blue-300" : "bg-white/5 border-white/10 text-slate-400 hover:text-white"}`}>{l}</button>
        ))}
        {live && <span className="ml-auto inline-flex items-center gap-1.5 text-[10px] font-bold text-emerald-400"><span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" /> updating live</span>}
      </div>
      <div className="max-h-[520px] overflow-y-auto pr-1 space-y-1.5">
        {plays.length === 0 && <p className="text-xs text-slate-600 py-6 text-center">Nothing matches this filter yet.</p>}
        {plays.map((p) => (
          <div key={p.id} className={`flex items-center gap-3 rounded-xl border px-3 py-2.5 text-xs ${fresh(p) ? "ds-slide" : ""} ${p.scoring ? "border-white/10 bg-white/[0.05]" : "border-white/[0.04] bg-white/[0.015]"}`}>
            <div className="w-14 shrink-0 text-center leading-tight">
              <p className="font-black text-slate-300 tabular-nums">{p.clock}</p>
              <p className="text-[9px] text-slate-600">{String(p.period).replace(/ Quarter/, "").replace(/Quarter/, "Q")}</p>
            </div>
            <TeamLogo abbr={p.team} className="h-5 w-5 shrink-0" />
            <span className={`shrink-0 w-10 text-center rounded-md px-1 py-0.5 text-[9px] font-black uppercase tracking-wider ${KIND_STYLE[p.kind] || KIND_STYLE.OTHER}`}>{p.kind === "OTHER" ? "•" : p.kind}</span>
            <div className="flex-1 min-w-0 leading-snug"><PlaySentence p={p} /></div>
            {p.scoring && (
              <div className="shrink-0 text-right">
                <p className="font-black tabular-nums text-white">{p.away_score}<span className="text-slate-600 font-normal"> - </span>{p.home_score}</p>
                <p className={`text-[10px] font-black ${p.points === 3 ? "text-purple-300" : "text-emerald-400"}`}>+{p.points}</p>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

const TABS = [["live", "Live Games"], ["moneyline", "Moneyline"], ["players", "Player Stats"]];

function App() {
  const [tab, setTab] = useState("live");
  const [activeDate, setActiveDate] = useState("today");
  const [customDate, setCustomDate] = useState("");
  const [games, setGames] = useState([]);
  const [selectedGame, setSelectedGame] = useState(null);
  const [allTeams, setAllTeams] = useState([]);

  const [rosterAway, setRosterAway] = useState(null);
  const [rosterHome, setRosterHome] = useState(null);
  const [oncourt, setOncourt] = useState(null);
  const [gameView, setGameView] = useState("roster");

  const [boxData, setBoxData] = useState(null);
  const [boxLoading, setBoxLoading] = useState(false);
  const [boxTab, setBoxTab] = useState("away");
  const [showBoxModal, setShowBoxModal] = useState(false);
  const [simGame, setSimGame] = useState(null);

  const [sel, setSel] = useState(null);
  const [summary, setSummary] = useState(null);
  const [player, setPlayer] = useState(null);
  const [market, setMarket] = useState(null);
  const [playerLoading, setPlayerLoading] = useState(false);
  const [playerError, setPlayerError] = useState("");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [chartStat, setChartStat] = useState("pts");
  const [chartSet, setChartSet] = useState("recent");

  const [compare, setCompare] = useState([]);
  const [showCompare, setShowCompare] = useState(false);

  const [power, setPower] = useState(null);
  const [moneyline, setMoneyline] = useState(null);
  const [mlLoading, setMlLoading] = useState(false);
  const [gameFilter, setGameFilter] = useState("all");
  const [leaders, setLeaders] = useState(null);
  const [statsView, setStatsView] = useState(null); // "results" | "projections"; null = pick automatically

  const [backendError, setBackendError] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);

  const playerReq = useRef(0);

  // --- PLAYER + MARKET ------------------------------------------------------
  const loadPlayer = useCallback((pid, opponent) => {
    const reqId = ++playerReq.current;
    setPlayerLoading(true); setPlayerError(""); setMarket(null);
    getJSON(`/player-stats?person_id=${pid}&opponent=${opponent}`)
      .then((data) => {
        if (reqId !== playerReq.current) return;
        if (data.error) { setPlayer(null); setPlayerError(data.error); return; }
        setPlayer(data);
        getJSON(`/market?person_id=${pid}&opponent=${opponent}`)
          .then((m) => reqId === playerReq.current && setMarket(m))
          .catch(() => reqId === playerReq.current && setMarket({ available: false, reason: "error" }));
      })
      .catch(() => reqId === playerReq.current && setPlayerError("Couldn't reach the backend."))
      .finally(() => reqId === playerReq.current && setPlayerLoading(false));
  }, []);

  const openPlayer = useCallback((p, forcedOpp) => {
    const g = games.find((x) => x.away_team === p.team || x.home_team === p.team);
    const opp = forcedOpp || p.opp || (g ? (g.away_team === p.team ? g.home_team : g.away_team) : null);
    setSearchQuery(""); setSearchResults([]);
    setSel({ id: p.id, name: p.name, team: p.team, opponent: opp });
    setPlayer(null); setPlayerError(""); setMarket(null); setChartSet("recent");
    setDrawerOpen(true);
    if (opp) loadPlayer(p.id, opp); else setPlayerLoading(false);
  }, [games, loadPlayer]);

  // No opponent picked: show the player's recent averages instead of an empty panel
  useEffect(() => {
    if (!drawerOpen || !sel?.id || sel.opponent) return;
    let cancelled = false;
    setSummary(null);
    getJSON(`/player-summary?person_id=${sel.id}`)
      .then((d) => { if (!cancelled) setSummary(d); })
      .catch(() => { if (!cancelled) setSummary({ error: "Couldn't load averages" }); });
    return () => { cancelled = true; };
  }, [drawerOpen, sel?.id, sel?.opponent]);

  const changeOpponent = (opp) => { if (!sel || !opp) return; setSel({ ...sel, opponent: opp }); loadPlayer(sel.id, opp); };
  const addToCompare = () => { if (player) setCompare((prev) => (prev.some((c) => c.id === player.id && c.opponent === player.opponent) ? prev : [...prev, player].slice(-2))); };
  const inCompare = player && compare.some((c) => c.id === player.id && c.opponent === player.opponent);

  // --- SCHEDULE -------------------------------------------------------------
  const loadSchedule = useCallback(() => {
    let url = `/schedule?day=${activeDate}`;
    if (activeDate === "custom") { if (!customDate) return; url = `/schedule?custom_date=${customDate}`; }
    getJSON(url)
      .then((data) => {
        setBackendError(false);
        setGames(data);
        setSelectedGame((prev) => (!data.length ? null : (prev && data.find((g) => g.id === prev.id)) || data[0]));
      })
      .catch(() => setBackendError(true));
  }, [activeDate, customDate]);

  useEffect(() => { getJSON('/teams').then(setAllTeams).catch(() => setBackendError(true)); }, []);
  useEffect(() => { loadSchedule(); }, [loadSchedule]);
  useEffect(() => {
    if (activeDate !== "today") return;
    const t = setInterval(loadSchedule, 12000);
    return () => clearInterval(t);
  }, [activeDate, loadSchedule]);

  const awayTeam = selectedGame?.away_team;
  const homeTeam = selectedGame?.home_team;
  useEffect(() => { if (selectedGame) setGameView(selectedGame.state === "pre" ? "roster" : "pbp"); }, [selectedGame?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const slateDate = games[0]?.date;

  useEffect(() => {
    if (!awayTeam || !homeTeam) { setRosterAway(null); setRosterHome(null); return; }
    let cancelled = false;
    setRosterAway(null); setRosterHome(null);
    Promise.all([getJSON(`/roster/${awayTeam}`), getJSON(`/roster/${homeTeam}`)])
      .then(([a, h]) => { if (!cancelled) { setRosterAway(a); setRosterHome(h); } })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [awayTeam, homeTeam]);

  // Daily power score (follows the slate you're viewing, so it changes every day)
  useEffect(() => {
    if (!games.length) return;
    setPower(null);
    getJSON(`/power-scores?limit=30${slateDate ? `&date=${slateDate}` : ""}`).then(setPower).catch(() => setPower({ players: [] }));
  }, [slateDate, games.length]);

  // Daily leaders: who actually played best on the slate you're viewing (real box scores)
  useEffect(() => {
    if (tab !== "players" || !games.length) return;
    let cancelled = false;
    const load = () => getJSON(`/daily-leaders?limit=50${slateDate ? `&date=${slateDate}` : ""}`)
      .then((d) => { if (!cancelled) setLeaders(d); }).catch(() => { if (!cancelled) setLeaders({ players: [] }); });
    setLeaders(null);
    load();
    const t = setInterval(load, 60000); // refresh live games every minute
    return () => { cancelled = true; clearInterval(t); };
  }, [tab, slateDate, games.length]);

  // Moneyline (simulates every game on the slate)
  useEffect(() => {
    if (tab !== "moneyline" || !games.length) return;
    setMlLoading(true);
    getJSON(`/moneyline${slateDate ? `?date=${slateDate}` : ""}`).then(setMoneyline).catch(() => setMoneyline({ games: [] })).finally(() => setMlLoading(false));
  }, [tab, slateDate, games.length]);

  useEffect(() => {
    if (searchQuery.trim().length < 2) { setSearchResults([]); return; }
    const t = setTimeout(() => getJSON(`/search?q=${encodeURIComponent(searchQuery.trim())}`).then(setSearchResults).catch(() => {}), 250);
    return () => clearTimeout(t);
  }, [searchQuery]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key !== "Escape") return;
      if (showCompare) setShowCompare(false);
      else if (simGame) setSimGame(null);
      else if (drawerOpen) setDrawerOpen(false);
      else if (showBoxModal) setShowBoxModal(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [showCompare, simGame, drawerOpen, showBoxModal]);

  // --- BOX SCORE ------------------------------------------------------------
  const fetchBox = useCallback((game, silent = false) => {
    if (!silent) { setBoxLoading(true); setBoxData(null); }
    getJSON(`/game-details/${game.id}?away=${game.away_team}&home=${game.home_team}`)
      .then(setBoxData)
      .catch(() => { if (!silent) setBoxData({ available: false, teams: [] }); })
      .finally(() => { if (!silent) setBoxLoading(false); });
  }, []);

  const handleOpenGame = (game) => { setSelectedGame(game); setBoxTab("away"); setShowBoxModal(true); fetchBox(game); };

  useEffect(() => {
    if (!showBoxModal || !selectedGame || boxData?.state !== "in") return;
    const t = setInterval(() => fetchBox(selectedGame, true), 15000);
    return () => clearInterval(t);
  }, [showBoxModal, selectedGame, boxData?.state, fetchBox]);

  // Who's on the court (live games only)
  const isLive = selectedGame?.state === "in";
  useEffect(() => {
    if (!isLive || !awayTeam) { setOncourt(null); return; }
    let dead = false;
    const pull = () => getJSON(`/oncourt?away=${awayTeam}&home=${homeTeam}&game_id=${selectedGame.id}`)
      .then((d) => { if (!dead) setOncourt(d.available ? { ids: new Set(d.ids), espn: new Set(d.espn_ids), names: new Set(d.names), clock: d.clock, period: d.period } : null); })
      .catch(() => {});
    pull();
    const t = setInterval(pull, 10000);
    return () => { dead = true; clearInterval(t); };
  }, [isLive, awayTeam, homeTeam, selectedGame?.id]);

  const isOn = oncourt ? (p) => !!((p.id && oncourt.ids.has(String(p.id))) || (p.espn_id && oncourt.espn.has(String(p.espn_id))) || (p.key && oncourt.names.has(p.key))) : null;

  const oppOf = (team) => (team === selectedGame?.away_team ? selectedGame?.home_team : selectedGame?.away_team);
  const pickFromBox = (p, teamAbbr) => { setShowBoxModal(false); openPlayer({ id: p.id, name: p.name, team: teamAbbr }, oppOf(teamAbbr)); };
  const pickFromRoster = (p, team) => { setShowBoxModal(false); openPlayer({ id: p.id, name: p.name, team }, oppOf(team)); };
  const pickFromSim = (p, team) => {
    const g = simGame; setSimGame(null);
    openPlayer({ id: p.id, name: p.name, team }, team === g.away_team ? g.home_team : g.away_team);
  };

  const boxTeam = boxData?.teams?.find((t) => t.side === boxTab);
  const boxAway = boxData?.teams?.find((t) => t.side === "away");
  const boxHome = boxData?.teams?.find((t) => t.side === "home");

  const playerGame = player && games.find((g) => (g.away_team === player.team && g.home_team === player.opponent) || (g.home_team === player.team && g.away_team === player.opponent));
  const shownPlayer = player && sel && player.id === sel.id ? player : null;
  const pr = shownPlayer?.projections;
  const chartGames = shownPlayer ? (chartSet === "vs" ? shownPlayer.vsGames : shownPlayer.recentGames) : [];
  const marketLine = market?.available ? market.lines?.[chartStat]?.line : undefined;
  const liveCount = games.filter((g) => g.state === "in").length;

  const powerPlayers = power?.players || [];
  const filteredPower = powerPlayers.filter((p) => gameFilter === "all" || p.team === gameFilter || p.opp === gameFilter);
  const filteredLeaders = (leaders?.players || []).filter((p) => gameFilter === "all" || p.team === gameFilter || p.opp === gameFilter);
  const hasResults = (leaders?.players || []).length > 0;
  const view = statsView || (hasResults ? "results" : "projections");

  return (
    <div className="min-h-screen bg-[#05070a] text-white pb-28 relative ds-glow">
      <style>{GLOBAL_CSS}</style>
      <div className="max-w-6xl mx-auto px-4 pt-8">

        {/* Header */}
        <header className="mb-6 flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
          <div>
            <h1 className="text-4xl font-black tracking-tight leading-none">
              DAT<span className="bg-gradient-to-r from-blue-500 to-purple-400 bg-clip-text text-transparent">STAT</span><span className="text-purple-400">!</span>
            </h1>
            <p className="text-[11px] font-semibold tracking-[0.25em] text-slate-500 mt-2 uppercase flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse"></span> Know the line before it moves
            </p>
          </div>
          <div className="relative w-full md:w-80">
            <input
              type="text" placeholder="Search NBA players..." value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full bg-white/5 border border-white/10 rounded-full px-5 py-2.5 text-sm text-white focus:outline-none focus:border-blue-500 backdrop-blur-md transition-all"
            />
            {searchResults.length > 0 && (
              <div className="absolute top-12 left-0 w-full bg-slate-950/95 border border-white/10 rounded-2xl p-2 z-40 shadow-2xl backdrop-blur-xl">
                {searchResults.map((p) => (
                  <div key={p.id} onClick={() => openPlayer(p)} className="flex items-center gap-3 p-2 hover:bg-white/10 rounded-xl cursor-pointer">
                    <Headshot id={p.id} className="h-8 w-8" />
                    <div><p className="text-sm font-bold">{p.name}</p><p className="text-xs text-slate-500">{p.team}</p></div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </header>

        {/* Tabs + slate */}
        <nav className="mb-8 flex flex-wrap items-center justify-between gap-4 border-b border-white/5 pb-4">
          <div className="flex gap-1 rounded-full bg-white/[0.04] border border-white/5 p-1">
            {TABS.map(([k, label]) => (
              <button key={k} onClick={() => setTab(k)} className={`px-5 py-2 rounded-full text-xs font-bold tracking-wide transition-all flex items-center gap-2 ${tab === k ? "bg-blue-600 text-white shadow-[0_0_18px_rgba(59,130,246,.35)]" : "text-slate-400 hover:text-white"}`}>
                {label}
                {k === "live" && liveCount > 0 && <span className="px-1.5 rounded-full bg-emerald-500/20 text-emerald-300 text-[10px]">{liveCount} live</span>}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-3">
            <select value={activeDate} onChange={(e) => setActiveDate(e.target.value)} className="bg-white/5 border border-white/10 rounded-full px-4 py-2 text-xs font-bold text-white focus:outline-none focus:border-blue-500 cursor-pointer hover:bg-white/10">
              <option className="bg-[#05070a]" value="today">Today</option>
              <option className="bg-[#05070a]" value="yesterday">Yesterday</option>
              <option className="bg-[#05070a]" value="tomorrow">Tomorrow</option>
              <option className="bg-[#05070a]" value="custom">Custom date</option>
            </select>
            {activeDate === "custom" && <input type="date" value={customDate} onChange={(e) => setCustomDate(e.target.value)} className="bg-white/5 border border-white/10 rounded-full px-4 py-1.5 text-xs font-bold text-white focus:outline-none focus:border-blue-500" />}
          </div>
        </nav>

        {backendError && (
          <div className="mb-6 rounded-2xl border border-red-500/20 bg-red-500/5 p-5 text-sm text-red-400">
            ⚠️ <strong>Backend offline.</strong> Run <code className="bg-red-950 px-2 py-1 rounded">uvicorn backend.main:app --reload</code> in your project root.
          </div>
        )}
        {games[0]?.shifted_from && (
          <p className="mb-4 text-[11px] font-semibold text-blue-300/80">No NBA games on {new Date(`${games[0].shifted_from}T12:00:00`).toLocaleDateString([], { weekday: "long", month: "short", day: "numeric" })}, so here's the {games[0].date > games[0].shifted_from ? "next" : "most recent"} slate: {new Date(`${games[0].date}T12:00:00`).toLocaleDateString([], { weekday: "long", month: "short", day: "numeric" })}.</p>
        )}
        {games[0]?.fallback && (
          <p className="mb-4 text-[11px] font-semibold text-amber-400/80">No live games found for this date, so these are the most recent games in your dataset ({games[0].game_date}).</p>
        )}

        {/* ============================ LIVE GAMES ============================ */}
        {tab === "live" && (
          <>
            {games.length === 0 && !backendError && <p className="text-sm text-slate-500 mb-8">No games found for this date.</p>}
            <section className="mb-10 grid grid-cols-1 md:grid-cols-3 gap-4">
              {games.map((g) => {
                const live = g.state === "in", hasScores = live || g.state === "post", selected = selectedGame?.id === g.id;
                const o = g.odds;
                return (
                  <div key={g.id} onClick={() => handleOpenGame(g)}
                    className={`cursor-pointer rounded-2xl border p-5 transition-all duration-300 hover:-translate-y-0.5 active:scale-[.98] ${selected ? "bg-blue-600/10 border-blue-500 shadow-[0_0_24px_rgba(59,130,246,0.18)]" : "bg-white/[0.04] border-white/5 hover:border-white/15 hover:bg-white/[0.07]"}`}>
                    <div className="flex justify-between items-center mb-3">
                      <p className={`text-[10px] font-bold uppercase tracking-wider flex items-center gap-1.5 ${live ? "text-emerald-400" : "text-slate-400"}`}>
                        {live && <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />}{g.status}
                      </p>
                      <span className="text-[9px] font-bold text-slate-500 uppercase">{hasScores ? "Box score" : "Rosters"} ›</span>
                    </div>
                    <div className="flex justify-between items-center">
                      <div className="flex items-center gap-2"><TeamLogo abbr={g.away_team} className="h-8 w-8" /><span className="text-lg font-black">{g.away_team}</span></div>
                      <div className="text-center px-2">
                        {hasScores ? (
                          <span className="text-2xl font-black tracking-tight">
                            <Tick value={g.away_score} /> <span className="text-slate-600 font-normal">-</span> <Tick value={g.home_score} />
                          </span>
                        ) : <span className="text-sm font-black text-slate-500">{formatStart(g.start) || "VS"}</span>}
                      </div>
                      <div className="flex items-center gap-2"><span className="text-lg font-black">{g.home_team}</span><TeamLogo abbr={g.home_team} className="h-8 w-8" /></div>
                    </div>
                    {o && (o.details || o.total) && (
                      <div className="mt-3 pt-3 border-t border-white/5 flex justify-between text-[10px] font-bold text-slate-500">
                        <span>Line <span className="text-amber-300"><Tick value={o.details || "–"} /></span></span>
                        <span>O/U <span className="text-amber-300"><Tick value={o.total ?? "–"} /></span></span>
                        {o.home_ml != null && <span>ML <span className="text-amber-300">{fmtML(o.away_ml)}/{fmtML(o.home_ml)}</span></span>}
                      </div>
                    )}
                  </div>
                );
              })}
            </section>

            {selectedGame && (
              <Panel className="mb-10 p-6">
                <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
                  <h3 className="text-md font-bold tracking-wide flex items-center gap-2">
                    <TeamLogo abbr={awayTeam} className="h-6 w-6" /> {awayTeam} <span className="text-slate-600">@</span> {homeTeam} <TeamLogo abbr={homeTeam} className="h-6 w-6" />
                    {oncourt && <span className="ml-2 text-[10px] font-bold text-emerald-400">{oncourt.period ? `Q${oncourt.period} ` : ""}{oncourt.clock ? String(oncourt.clock).replace(/PT0?(\d+)M([\d.]+)S/, (_, m, s) => `${m}:${String(Math.floor(+s)).padStart(2, "0")}`) : ""}</span>}
                  </h3>
                  <div className="flex items-center gap-3">
                    <p className="text-[11px] text-slate-500 hidden md:block">Tap a player for the full prediction for this game.</p>
                    <button onClick={() => setSimGame(selectedGame)} className="rounded-full bg-gradient-to-r from-blue-600 to-purple-600 hover:from-blue-500 hover:to-purple-500 px-4 py-2 text-xs font-bold shadow-lg">⚡ Simulate this game</button>
                  </div>
                </div>
                <div className="flex gap-1 mb-5 rounded-full bg-white/[0.04] border border-white/5 p-1 w-fit">
                  {[["roster", "Rosters"], ["pbp", "Play-by-play"]].map(([k, l]) => (
                    <button key={k} onClick={() => setGameView(k)} className={`px-4 py-1.5 rounded-full text-xs font-bold transition-all flex items-center gap-1.5 ${gameView === k ? "bg-white/10 text-white" : "text-slate-500 hover:text-white"}`}>
                      {k === "pbp" && isLive && <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />}{l}
                    </button>
                  ))}
                </div>
                {gameView === "pbp" ? <PlayByPlay game={selectedGame} live={isLive} /> : (<>
                {(rosterAway?.source === "dataset" || rosterHome?.source === "dataset") && <p className="mb-3 text-[11px] text-amber-400/80">Couldn't reach ESPN's roster feed, showing players from your dataset.</p>}
                {(rosterAway && !rosterAway.injuries_ok) && <p className="mb-3 text-[11px] text-slate-500">Injury report unavailable right now, everyone shows as Active.</p>}
                {!rosterAway || !rosterHome ? (
                  <p className="text-sm text-slate-500 py-8 text-center animate-pulse">Loading rosters…</p>
                ) : (
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
                    <RosterList team={awayTeam} roster={rosterAway} activeId={sel?.id} isOn={isOn} onPick={(p) => pickFromRoster(p, awayTeam)} />
                    <RosterList team={homeTeam} roster={rosterHome} activeId={sel?.id} isOn={isOn} onPick={(p) => pickFromRoster(p, homeTeam)} />
                  </div>
                )}
                </>)}
              </Panel>
            )}

            {/* Daily power score */}
            <Panel className="p-6">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="text-md font-bold tracking-wide flex items-center gap-2"><span>⚡</span> Power Score <span className="text-[11px] font-semibold text-slate-500">· {slateDate ? new Date(`${slateDate}T12:00:00`).toLocaleDateString([], { weekday: "long", month: "short", day: "numeric" }) : "today"}</span></h3>
                <button onClick={() => setTab("players")} className="text-[11px] font-bold text-blue-400 hover:text-blue-300">See all projections ›</button>
              </div>
              <p className="text-[11px] text-slate-500 mt-1 mb-5">Rebuilt for each day's slate: half recent form (last 10 games, weighted to the last 3), half tonight's projected output against that night's opponent. Questionable players are discounted, injured players are left out.</p>
              {!power && <p className="text-sm text-slate-500 animate-pulse">Ranking tonight's players…</p>}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {powerPlayers.slice(0, 12).map((p, index) => (
                  <div key={p.id} onClick={() => openPlayer(p, p.opp)} className="cursor-pointer rounded-2xl border border-white/5 bg-white/[0.03] p-4 hover:bg-white/[0.07] transition-all">
                    <div className="flex items-center gap-4">
                      <Headshot id={p.id} className="h-12 w-12 border border-white/10" />
                      <div className="flex-1 min-w-0">
                        <div className="flex justify-between items-center gap-2">
                          <p className="text-sm font-bold truncate">{p.name}</p>
                          <span className="text-[9px] font-extrabold text-blue-400">#{index + 1}</span>
                        </div>
                        <p className="text-[11px] text-slate-500 flex items-center gap-1.5 mt-0.5"><TeamLogo abbr={p.team} className="h-3.5 w-3.5" />{p.team} {p.home ? "vs" : "@"} {p.opp}</p>
                        <p className="text-[11px] text-slate-400 mt-0.5">Proj <strong className="text-white">{p.proj.pts}</strong> / {p.proj.reb} / {p.proj.ast} {p.status !== "Active" && <StatusBadge status={p.status} />}</p>
                      </div>
                      <div className="text-right">
                        <p className="text-2xl font-black leading-none"><Tick value={p.power} /></p>
                        <p className={`text-[10px] font-bold mt-1 ${p.trend === "up" ? "text-emerald-400" : p.trend === "down" ? "text-red-400" : "text-slate-500"}`}>{p.trend === "up" ? "▲ Hot" : p.trend === "down" ? "▼ Cold" : "● Steady"}</p>
                      </div>
                    </div>
                    <div className="mt-3 h-1 rounded-full bg-white/5 overflow-hidden"><div className="h-full rounded-full bg-gradient-to-r from-blue-600 to-purple-500" style={{ width: `${p.power}%` }} /></div>
                  </div>
                ))}
              </div>
            </Panel>
          </>
        )}

        {/* ============================= MONEYLINE ============================ */}
        {tab === "moneyline" && (
          <section>
            <div className="mb-5">
              <h2 className="text-xl font-black">Moneyline predictions</h2>
              <p className="text-[11px] text-slate-500 mt-1">Every game is simulated 1,500 times from player projections, injuries and minutes, then calibrated: pulled toward even, given home-court, blended with the betting spread when one is posted, and run at real NBA volatility (~12 points). “Fair” odds are what our win chance is worth; a value flag means we differ from the book by 4+ points.</p>
            </div>
            {mlLoading && <p className="text-sm text-slate-500 py-16 text-center animate-pulse">Simulating every game on the slate…</p>}
            {!mlLoading && moneyline?.games?.length === 0 && <p className="text-sm text-slate-500">No games to predict for this date.</p>}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {!mlLoading && moneyline?.games?.map((g) => {
                const o = g.odds || {};
                return (
                  <Panel key={g.id} className="p-5">
                    <div className="flex justify-between items-center mb-4">
                      <p className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">{g.state === "pre" ? (formatStart(g.start) || g.status) : g.status}</p>
                      {g.value_side && <span className="px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-300 text-[10px] font-black uppercase tracking-wider">Value · {g.value_side}</span>}
                    </div>
                    {g.error ? <p className="text-xs text-slate-500">{g.error}</p> : (
                      <>
                        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3 mb-5">
                          <div className="flex items-center gap-3"><TeamLogo abbr={g.away_team} className="h-10 w-10" /><div><p className="text-xl font-black">{g.away_team}</p><p className="text-[11px] text-slate-500">proj <strong className="text-blue-300">{g.proj_score.away}</strong></p></div></div>
                          <span className="text-[10px] font-bold text-slate-600">@</span>
                          <div className="flex items-center gap-3 justify-end text-right"><div><p className="text-xl font-black">{g.home_team}</p><p className="text-[11px] text-slate-500">proj <strong className="text-purple-300">{g.proj_score.home}</strong></p></div><TeamLogo abbr={g.home_team} className="h-10 w-10" /></div>
                        </div>
                        <ProbBar away={g.win_prob.away} home={g.win_prob.home} awayLabel={g.away_team} homeLabel={g.home_team} />
                        <div className="mt-4 grid grid-cols-3 gap-2 text-center">
                          <div className="rounded-xl bg-white/5 p-2.5"><Label>Our pick</Label><p className="text-lg font-black text-white">{g.pick}</p><p className={`text-[10px] font-bold ${g.confidence === "High" ? "text-emerald-400" : g.confidence === "Medium" ? "text-amber-400" : "text-slate-500"}`}>{g.confidence}</p></div>
                          <div className="rounded-xl bg-white/5 p-2.5"><Label>Fair ML</Label><p className="text-sm font-black text-blue-300">{fmtML(g.fair_ml.away)} / {fmtML(g.fair_ml.home)}</p></div>
                          <div className="rounded-xl bg-amber-500/[0.06] border border-amber-500/10 p-2.5"><Label className="text-amber-400/70">Market ML</Label><p className="text-sm font-black text-amber-300">{o.away_ml != null ? `${fmtML(o.away_ml)} / ${fmtML(o.home_ml)}` : "–"}</p></div>
                        </div>
                        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
                          <span>Spread: model <strong className="text-slate-300">{g.home_team} {g.model_spread > 0 ? "-" : "+"}{Math.abs(g.model_spread)}</strong>{o.details ? <> · market <strong className="text-amber-300">{o.details}</strong></> : null}</span>
                          <span>Total: model <strong className="text-slate-300">{g.model_total}</strong>{o.total ? <> · market <strong className="text-amber-300">{o.total}</strong></> : null}</span>
                        </div>
                        {g.edge && <p className="mt-2 text-[11px] text-slate-500">Edge vs market: <span className={g.edge.home > 0 ? "text-emerald-400" : "text-red-400"}>{g.home_team} {g.edge.home > 0 ? "+" : ""}{(g.edge.home * 100).toFixed(1)}%</span> · <span className={g.edge.away > 0 ? "text-emerald-400" : "text-red-400"}>{g.away_team} {g.edge.away > 0 ? "+" : ""}{(g.edge.away * 100).toFixed(1)}%</span></p>}
                        <button onClick={() => setSimGame(g)} className="mt-4 w-full rounded-xl bg-white/5 hover:bg-white/10 py-2.5 text-xs font-bold transition-all">Open full simulation ›</button>
                      </>
                    )}
                  </Panel>
                );
              })}
            </div>
          </section>
        )}

        {/* =========================== PLAYER STATS =========================== */}
        {tab === "players" && (
          <section>
            <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
              <div>
                <h2 className="text-xl font-black">{view === "results" ? "Top performers" : "Player stat predictions"}</h2>
                <p className="text-[11px] text-slate-500 mt-1">
                  {view === "results"
                    ? `Who actually played best ${leaders?.status === "live" ? "so far " : ""}on this slate, ranked by Game Score (one number for a whole box-score line: ~10 is average, 30+ is a huge night).`
                    : "Each player's projected line against tonight's opponent. Tap anyone for the full breakdown, market line and game-by-game chart."}
                </p>
                <div className="mt-3 inline-flex rounded-full bg-white/5 border border-white/10 p-1">
                  {[["results", "Results"], ["projections", "Projections"]].map(([k, label]) => (
                    <button key={k} onClick={() => setStatsView(k)} className={`px-4 py-1.5 rounded-full text-[11px] font-bold transition-all flex items-center gap-1.5 ${view === k ? "bg-blue-600 text-white" : "text-slate-400 hover:text-white"}`}>
                      {label}{k === "results" && leaders?.status === "live" && <span className="h-1.5 w-1.5 rounded-full bg-red-500 animate-pulse" />}
                    </button>
                  ))}
                </div>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <button onClick={() => setGameFilter("all")} className={`px-3 py-1.5 rounded-full text-[11px] font-bold border ${gameFilter === "all" ? "bg-blue-600/20 border-blue-500 text-blue-300" : "bg-white/5 border-white/10 text-slate-400"}`}>All games</button>
                {games.map((g) => (
                  <button key={g.id} onClick={() => setGameFilter(gameFilter === g.home_team ? "all" : g.home_team)} className={`px-3 py-1.5 rounded-full text-[11px] font-bold border flex items-center gap-1.5 ${gameFilter === g.home_team || gameFilter === g.away_team ? "bg-blue-600/20 border-blue-500 text-blue-300" : "bg-white/5 border-white/10 text-slate-400"}`}>
                    {g.away_team} @ {g.home_team}
                  </button>
                ))}
              </div>
            </div>
            {view === "results" && (
              <>
                {!leaders && <p className="text-sm text-slate-500 py-16 text-center animate-pulse">Pulling today's box scores…</p>}
                {leaders && !hasResults && (
                  <Panel className="p-8 text-center">
                    <p className="text-sm text-slate-400">{leaders.status === "upcoming" ? "No games have tipped off yet on this slate. Results show up here once they start." : "No results for this date."}</p>
                    <button onClick={() => setStatsView("projections")} className="mt-3 text-[11px] font-bold text-blue-400 hover:text-blue-300">See projections instead ›</button>
                  </Panel>
                )}
                {filteredLeaders.length > 0 && (
                  <Panel className="overflow-hidden">
                    <div className="overflow-x-auto">
                      <table className="w-full text-sm whitespace-nowrap">
                        <thead>
                          <tr className="text-[10px] uppercase tracking-widest text-slate-500 border-b border-white/5">
                            <th className="text-left font-bold pl-5 pr-2 py-3">#</th>
                            <th className="text-left font-bold px-3 py-3">Player</th>
                            <th className="text-left font-bold px-3 py-3">Game</th>
                            <th className="font-bold px-3 py-3 text-right">GmSc</th>
                            <th className="font-bold px-3 py-3 text-right text-blue-400">PTS</th>
                            <th className="font-bold px-3 py-3 text-right text-purple-400">REB</th>
                            <th className="font-bold px-3 py-3 text-right text-emerald-400">AST</th>
                            <th className="font-bold px-3 py-3 text-right">STL</th>
                            <th className="font-bold px-3 py-3 text-right">BLK</th>
                            <th className="font-bold px-3 py-3 text-right">FG</th>
                            <th className="font-bold px-3 py-3 text-right">3PT</th>
                            <th className="font-bold px-3 py-3 text-right">MIN</th>
                            <th className="font-bold px-5 py-3 text-right">vs Proj</th>
                          </tr>
                        </thead>
                        <tbody>
                          {filteredLeaders.map((p) => {
                            const diff = p.proj_pts == null ? null : Math.round((p.pts - p.proj_pts) * 10) / 10;
                            return (
                              <tr key={`${p.team}-${p.name}`} onClick={() => p.id && openPlayer(p, p.opp)} className={`border-b border-white/[0.03] last:border-0 transition-all ${p.id ? "cursor-pointer hover:bg-white/[0.05]" : ""}`}>
                                <td className={`pl-5 pr-2 font-black ${p.rank <= 3 ? "text-amber-400" : "text-slate-500"}`}>{p.rank}</td>
                                <td className="px-3 py-3"><div className="flex items-center gap-3"><Headshot id={p.id} className="h-9 w-9" /><div><p className="font-bold">{p.name}</p><p className="text-[10px] text-slate-500">{p.team}</p></div></div></td>
                                <td className="px-3 text-xs text-slate-400"><span className="inline-flex items-center gap-1.5">{p.home ? "vs" : "@"} <TeamLogo abbr={p.opp} className="h-4 w-4" />{p.opp}<span className={`ml-1 text-[10px] font-bold ${p.live ? "text-red-400" : "text-slate-600"}`}>{p.live ? `● ${p.game_status}` : p.game_status}</span></span></td>
                                <td className="px-3 text-right font-black">{p.gmsc}</td>
                                <td className="px-3 text-right font-black text-blue-300">{p.pts}</td>
                                <td className="px-3 text-right font-bold text-purple-300">{p.reb}</td>
                                <td className="px-3 text-right font-bold text-emerald-300">{p.ast}</td>
                                <td className="px-3 text-right text-slate-300">{p.stl}</td>
                                <td className="px-3 text-right text-slate-300">{p.blk}</td>
                                <td className="px-3 text-right text-xs text-slate-400">{p.fg}</td>
                                <td className="px-3 text-right text-xs text-slate-400">{p.fg3}</td>
                                <td className="px-3 text-right text-xs text-slate-400">{p.min}</td>
                                <td className={`px-5 text-right text-xs font-bold ${diff == null ? "text-slate-600" : diff >= 0 ? "text-emerald-400" : "text-red-400"}`}>{diff == null ? "—" : `${diff > 0 ? "+" : ""}${diff} pts`}</td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </Panel>
                )}
              </>
            )}
            {view === "projections" && (<>
            {!power && <p className="text-sm text-slate-500 py-16 text-center animate-pulse">Projecting every player on the slate…</p>}
            {power && filteredPower.length === 0 && <p className="text-sm text-slate-500">No projections for this slate.</p>}
            {filteredPower.length > 0 && (
              <Panel className="overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full text-sm whitespace-nowrap">
                    <thead>
                      <tr className="text-[10px] uppercase tracking-widest text-slate-500 border-b border-white/5">
                        <th className="text-left font-bold px-5 py-3">Player</th>
                        <th className="text-left font-bold px-3 py-3">Game</th>
                        <th className="font-bold px-3 py-3 text-right">Power</th>
                        <th className="font-bold px-3 py-3 text-right text-blue-400">PTS</th>
                        <th className="font-bold px-3 py-3 text-right text-purple-400">REB</th>
                        <th className="font-bold px-3 py-3 text-right text-emerald-400">AST</th>
                        <th className="font-bold px-3 py-3 text-right">Form</th>
                        <th className="px-5" />
                      </tr>
                    </thead>
                    <tbody>
                      {filteredPower.map((p) => (
                        <tr key={p.id} onClick={() => openPlayer(p, p.opp)} className="border-b border-white/[0.03] last:border-0 cursor-pointer hover:bg-white/[0.05] transition-all">
                          <td className="px-5 py-3"><div className="flex items-center gap-3"><Headshot id={p.id} className="h-9 w-9" /><div><p className="font-bold">{p.name}</p><p className="text-[10px] text-slate-500">{p.ppg} ppg last 10</p></div></div></td>
                          <td className="px-3 text-xs text-slate-400"><span className="inline-flex items-center gap-1.5"><TeamLogo abbr={p.team} className="h-4 w-4" />{p.team} <span className="text-slate-600">{p.home ? "vs" : "@"}</span> <TeamLogo abbr={p.opp} className="h-4 w-4" />{p.opp}</span></td>
                          <td className="px-3 text-right font-black">{p.power}</td>
                          <td className="px-3 text-right font-black text-blue-300">{p.proj.pts}</td>
                          <td className="px-3 text-right font-bold text-purple-300">{p.proj.reb}</td>
                          <td className="px-3 text-right font-bold text-emerald-300">{p.proj.ast}</td>
                          <td className={`px-3 text-right text-[11px] font-bold ${p.trend === "up" ? "text-emerald-400" : p.trend === "down" ? "text-red-400" : "text-slate-500"}`}>{p.trend === "up" ? "▲ Hot" : p.trend === "down" ? "▼ Cold" : "● Steady"}</td>
                          <td className="px-5 text-right">{p.status !== "Active" && <StatusBadge status={p.status} />}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>
            )}
            </>)}
          </section>
        )}
      </div>

      {/* ===================== Box score / pre-game rosters ===================== */}
      {showBoxModal && selectedGame && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-xl" onClick={() => setShowBoxModal(false)}>
          <div onClick={(e) => e.stopPropagation()} className="relative w-full max-w-4xl rounded-3xl border border-white/10 bg-[#090d16] p-6 shadow-2xl overflow-hidden max-h-[88vh] flex flex-col">
            <div className="flex justify-between items-center border-b border-white/10 pb-4 mb-4">
              <div>
                <h3 className="text-lg font-black tracking-wide">{selectedGame.state === "pre" ? "Game Preview" : "Box Score"}</h3>
                <p className="text-xs text-slate-400 flex items-center gap-2">
                  {selectedGame.away_team} @ {selectedGame.home_team} · {boxData?.status || selectedGame.status}
                  {boxData?.state === "in" && <span className="inline-flex items-center gap-1 text-emerald-400 font-bold"><span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />LIVE</span>}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button onClick={() => setSimGame(selectedGame)} className="rounded-full bg-gradient-to-r from-blue-600 to-purple-600 px-4 py-2 text-xs font-bold">⚡ Simulate</button>
                <button onClick={() => setShowBoxModal(false)} className="rounded-full bg-white/5 border border-white/10 h-8 w-8 text-xs font-bold hover:bg-white/10">✕</button>
              </div>
            </div>
            <div className="flex-1 overflow-y-auto space-y-4 pr-1 text-xs">
              <div className="rounded-2xl border border-white/5 bg-white/[0.02] p-5">
                <div className="flex justify-around items-center">
                  {[{ abbr: selectedGame.away_team, score: boxAway?.score ?? selectedGame.away_score }, { abbr: selectedGame.home_team, score: boxHome?.score ?? selectedGame.home_score }].map((t, idx) => (
                    <div key={t.abbr} className="flex items-center gap-6">
                      {idx === 1 && <span className="text-xs font-bold text-slate-500">@</span>}
                      <div className="text-center">
                        <TeamLogo abbr={t.abbr} className="h-12 w-12 mx-auto mb-2" />
                        <p className="font-bold text-sm">{t.abbr}</p>
                        <p className="text-3xl font-black mt-1">{selectedGame.state === "pre" ? "–" : <Tick value={t.score} />}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
              {boxLoading && <p className="text-center text-slate-500 py-8 animate-pulse">Loading…</p>}
              {!boxLoading && boxData?.available && (
                <>
                  <div className="flex gap-2">
                    {[["away", selectedGame.away_team], ["home", selectedGame.home_team]].map(([side, abbr]) => (
                      <button key={side} onClick={() => setBoxTab(side)} className={`flex items-center gap-2 px-4 py-2 rounded-full text-xs font-bold border transition-all ${boxTab === side ? "bg-blue-600/20 border-blue-500 text-blue-400" : "bg-white/5 border-white/10 text-slate-400 hover:text-white"}`}>
                        <TeamLogo abbr={abbr} className="h-4 w-4" /> {abbr}
                      </button>
                    ))}
                    <button onClick={() => setBoxTab("pbp")} className={`flex items-center gap-2 px-4 py-2 rounded-full text-xs font-bold border transition-all ${boxTab === "pbp" ? "bg-blue-600/20 border-blue-500 text-blue-400" : "bg-white/5 border-white/10 text-slate-400 hover:text-white"}`}>▶ Play-by-play</button>
                  </div>
                  {boxTab === "pbp" ? <PlayByPlay game={selectedGame} live={boxData?.state === "in"} /> : (<>
                  <BoxTable team={boxTeam} onPickPlayer={pickFromBox} isOn={isOn} />
                  <p className="text-[10px] text-slate-600">Tap a player to see their prediction for this game.</p>
                  </>)}
                </>
              )}
              {!boxLoading && boxData && !boxData.available && (
                <>
                  <p className="text-slate-500">{selectedGame.state === "pre" ? "Tip-off isn't until later, so there's no box score yet. Here's who's on each team and who's healthy." : "No box score for this game, here's who's on each team."}</p>
                  {!rosterAway || !rosterHome ? <p className="text-center text-slate-500 py-6 animate-pulse">Loading rosters…</p> : (
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                      <RosterList team={selectedGame.away_team} roster={rosterAway} isOn={isOn} onPick={(p) => pickFromRoster(p, selectedGame.away_team)} />
                      <RosterList team={selectedGame.home_team} roster={rosterHome} isOn={isOn} onPick={(p) => pickFromRoster(p, selectedGame.home_team)} />
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ============================ Player drawer ============================ */}
      {drawerOpen && sel && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm" onClick={() => setDrawerOpen(false)}>
          <aside onClick={(e) => e.stopPropagation()} className="w-full max-w-2xl h-full overflow-y-auto bg-[#090d16] border-l border-white/10 shadow-2xl flex flex-col">
            <div className="p-6 border-b border-white/5 flex items-start gap-4">
              <div className="h-20 w-20 rounded-full bg-gradient-to-tr from-blue-600 to-purple-500 p-[2px] shrink-0">
                <div className="h-full w-full rounded-full bg-[#0d131f] overflow-hidden flex items-center justify-center"><Headshot id={sel.id} className="h-full w-full scale-110" /></div>
              </div>
              <div className="min-w-0 flex-1">
                <h2 className="text-2xl font-black leading-tight">{sel.name}</h2>
                <p className="text-xs font-bold text-slate-400 mt-1 flex items-center gap-1.5"><TeamLogo abbr={sel.team} className="h-4 w-4" /> {sel.team}{shownPlayer?.position ? ` · ${shownPlayer.position}` : ""}</p>
              </div>
              <button onClick={() => setDrawerOpen(false)} className="rounded-full bg-white/5 border border-white/10 h-8 w-8 text-xs font-bold hover:bg-white/10 shrink-0">✕</button>
            </div>

            <div className="p-6 flex-1 space-y-6">
              <div className="flex flex-wrap items-center gap-3">
                <Label>Projected vs</Label>
                <select value={sel.opponent || ""} onChange={(e) => changeOpponent(e.target.value)} className="bg-slate-900 border border-white/10 rounded-lg px-3 py-1.5 text-xs font-bold text-white focus:outline-none focus:border-blue-500">
                  <option value="" disabled>Pick an opponent…</option>
                  {allTeams.filter((t) => t !== sel.team).map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
                {playerGame ? (
                  <span className="text-[11px] font-semibold text-slate-500">{playerGame.away_team} @ {playerGame.home_team} · {playerGame.state === "pre" ? (formatStart(playerGame.start) || playerGame.status) : playerGame.status}</span>
                ) : sel.opponent ? <span className="text-[11px] font-semibold text-amber-400/80">Not a scheduled game, hypothetical matchup</span> : null}
              </div>

              {!sel.opponent && (
                <div className="space-y-5">
                  <p className="text-[11px] font-semibold text-slate-500">{sel.team ? `${sel.name} isn't on the slate you're viewing, so here are his recent averages.` : "Recent averages."} Pick an opponent above for a matchup projection.</p>
                  {!summary && <p className="text-sm text-slate-500 py-8 text-center animate-pulse">Crunching recent games…</p>}
                  {summary?.error && <p className="text-sm text-red-400">{summary.error}</p>}
                  {summary?.averages && (
                    <>
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                        {summary.averages.map((a) => (
                          <div key={a.label} className="rounded-2xl bg-white/[0.03] border border-white/10 p-4">
                            <p className="text-[10px] uppercase tracking-widest font-bold text-slate-500">{a.label} <span className="normal-case tracking-normal text-slate-600">· {a.games} gp</span></p>
                            <div className="mt-3 flex items-end gap-4">
                              <div><p className="text-2xl font-black text-blue-300">{a.pts}</p><p className="text-[10px] font-bold text-slate-500">PTS</p></div>
                              <div><p className="text-lg font-black text-purple-300">{a.reb}</p><p className="text-[10px] font-bold text-slate-500">REB</p></div>
                              <div><p className="text-lg font-black text-emerald-300">{a.ast}</p><p className="text-[10px] font-bold text-slate-500">AST</p></div>
                            </div>
                            <p className="mt-3 text-[11px] text-slate-400">{a.min} min · {a.stl} stl · {a.blk} blk · {a.tov} tov</p>
                            <p className="text-[11px] text-slate-500">FG {a.fg_pct ?? "—"}% · 3P {a.fg3_pct ?? "—"}% · FT {a.ft_pct ?? "—"}%</p>
                          </div>
                        ))}
                      </div>
                      <div>
                        <Label>Last {summary.recentGames.length} games</Label>
                        <div className="mt-2 overflow-x-auto rounded-2xl border border-white/10">
                          <table className="w-full text-xs whitespace-nowrap">
                            <thead>
                              <tr className="text-[10px] uppercase tracking-widest text-slate-500 border-b border-white/5">
                                <th className="text-left font-bold px-4 py-2">Date</th>
                                <th className="text-left font-bold px-3 py-2">Opp</th>
                                <th className="font-bold px-3 py-2 text-right">MIN</th>
                                <th className="font-bold px-3 py-2 text-right text-blue-400">PTS</th>
                                <th className="font-bold px-3 py-2 text-right text-purple-400">REB</th>
                                <th className="font-bold px-3 py-2 text-right text-emerald-400">AST</th>
                                <th className="font-bold px-3 py-2 text-right">FG</th>
                                <th className="font-bold px-4 py-2 text-right">3PT</th>
                              </tr>
                            </thead>
                            <tbody>
                              {summary.recentGames.map((g, n) => (
                                <tr key={n} className="border-b border-white/[0.03] last:border-0">
                                  <td className="px-4 py-2 text-slate-400">{g.date}</td>
                                  <td className="px-3 text-slate-300"><span className="inline-flex items-center gap-1.5">{g.home === false ? "@" : "vs"} <TeamLogo abbr={g.opp} className="h-4 w-4" />{g.opp}{g.win != null && <span className={`ml-1 font-bold ${g.win ? "text-emerald-400" : "text-red-400"}`}>{g.win ? "W" : "L"}</span>}</span></td>
                                  <td className="px-3 text-right text-slate-400">{g.min}</td>
                                  <td className="px-3 text-right font-black text-blue-300">{g.pts}</td>
                                  <td className="px-3 text-right font-bold text-purple-300">{g.reb}</td>
                                  <td className="px-3 text-right font-bold text-emerald-300">{g.ast}</td>
                                  <td className="px-3 text-right text-slate-400">{g.fg}</td>
                                  <td className="px-4 text-right text-slate-400">{g.fg3}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    </>
                  )}
                </div>
              )}
              {playerError && <p className="rounded-xl border border-red-500/20 bg-red-500/5 px-4 py-3 text-xs text-red-400">⚠️ {playerError}</p>}
              {sel.opponent && !shownPlayer && playerLoading && <p className="text-sm text-slate-500 py-10 text-center animate-pulse">Running projection…</p>}

              {shownPlayer && (
                <div className={`space-y-5 ${playerLoading ? "opacity-50" : ""} transition-opacity`}>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <StatCard label="Minutes" value={pr.minutes} color="text-white" />
                    <StatCard label={`Points vs ${shownPlayer.opponent}`} value={pr.pts.pred} base={pr.pts.last10} color="text-blue-400" active={chartStat === "pts"} onClick={() => setChartStat("pts")} />
                    <StatCard label="Rebounds" value={pr.reb.pred} base={pr.reb.last10} color="text-purple-400" active={chartStat === "reb"} onClick={() => setChartStat("reb")} />
                    <StatCard label="Assists" value={pr.ast.pred} base={pr.ast.last10} color="text-emerald-400" active={chartStat === "ast"} onClick={() => setChartStat("ast")} />
                  </div>

                  <MarketCard market={market} player={shownPlayer} stat={chartStat} />

                  <div className="rounded-2xl border border-white/5 bg-white/[0.02] p-5">
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
                      <Label>{chartStat.toUpperCase()} · game by game</Label>
                      <div className="flex gap-1 text-[10px] font-bold">
                        <button onClick={() => setChartSet("recent")} className={`px-3 py-1 rounded-full ${chartSet === "recent" ? "bg-blue-600 text-white" : "bg-white/5 text-slate-400"}`}>Last 10</button>
                        <button onClick={() => setChartSet("vs")} className={`px-3 py-1 rounded-full ${chartSet === "vs" ? "bg-blue-600 text-white" : "bg-white/5 text-slate-400"}`}>vs {shownPlayer.opponent} ({shownPlayer.vsGames.length})</button>
                      </div>
                    </div>
                    <GameBars games={chartGames} stat={chartStat} projection={pr[chartStat].pred} marketLine={marketLine} />
                  </div>

                  <Breakdown player={shownPlayer} stat={chartStat} />

                  <p className={`text-[10px] font-semibold ${shownPlayer.source === "blend" ? "text-emerald-400/80" : "text-amber-400/80"}`}>
                    {shownPlayer.source === "blend" ? "Formula blended with your ML model" : `Formula only, ML model offline${shownPlayer.model_error ? ` (${shownPlayer.model_error})` : ""}`}
                    {shownPlayer.last_game_date && <span className="text-slate-600"> · data through {shownPlayer.last_game_date}</span>}
                  </p>

                  <div>
                    <Label className="mb-3">Game log</Label>
                    <div className="overflow-x-auto rounded-2xl border border-white/5 bg-white/[0.02]">
                      <table className="w-full text-xs whitespace-nowrap">
                        <thead><tr className="text-[10px] uppercase tracking-widest text-slate-500 border-b border-white/5">
                          <th className="text-left font-bold px-3 py-2.5">Game</th>
                          {["MIN", "PTS", "REB", "AST", "FG", "3PT"].map((c) => <th key={c} className="font-bold px-2 py-2.5 text-right">{c}</th>)}<th className="px-3" />
                        </tr></thead>
                        <tbody>
                          {chartGames.map((g, idx) => (
                            <tr key={idx} className="border-b border-white/[0.03] last:border-0">
                              <td className="px-3 py-2"><span className="font-bold text-slate-300">{g.matchup}</span> <span className="text-slate-600">{g.date}</span></td>
                              <td className="px-2 text-right text-slate-400">{g.min}</td><td className="px-2 text-right font-black">{g.pts}</td>
                              <td className="px-2 text-right">{g.reb}</td><td className="px-2 text-right">{g.ast}</td>
                              <td className="px-2 text-right text-slate-400">{g.fg}</td><td className="px-2 text-right text-slate-400">{g.fg3}</td>
                              <td className="px-3 text-right">{g.win !== null && <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${g.win ? "bg-emerald-500/10 text-emerald-400" : "bg-red-500/10 text-red-400"}`}>{g.win ? "W" : "L"}</span>}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {shownPlayer && (
              <div className="sticky bottom-0 p-4 border-t border-white/10 bg-[#090d16]/95 backdrop-blur flex gap-3">
                <button onClick={addToCompare} disabled={inCompare} className={`flex-1 rounded-xl px-5 py-3 text-xs font-bold transition-all ${inCompare ? "bg-white/5 text-slate-500 cursor-default" : "bg-blue-600 hover:bg-blue-500 text-white cursor-pointer"}`}>
                  {inCompare ? "✓ Added to compare" : "＋ Add to compare"}
                </button>
                {compare.length === 2 && <button onClick={() => setShowCompare(true)} className="rounded-xl px-5 py-3 text-xs font-bold bg-white/10 hover:bg-white/15 transition-all">Compare now</button>}
              </div>
            )}
          </aside>
        </div>
      )}

      {/* Compare tray */}
      {compare.length > 0 && !showCompare && (
        <div className="fixed bottom-4 left-1/2 -translate-x-1/2 z-40 flex items-center gap-3 rounded-full border border-white/10 bg-[#0c111b]/95 backdrop-blur-xl pl-3 pr-2 py-2 shadow-2xl">
          {compare.map((p, i) => (
            <span key={`${p.id}-${p.opponent}`} className="flex items-center gap-2 rounded-full bg-white/5 pl-1 pr-2 py-1 text-xs font-bold">
              <Headshot id={p.id} className="h-6 w-6" /> {p.name.split(" ").slice(-1)[0]}
              <button onClick={() => setCompare((c) => c.filter((_, j) => j !== i))} className="text-slate-500 hover:text-red-400">✕</button>
            </span>
          ))}
          {compare.length < 2 && <span className="text-[11px] text-slate-500 pr-1">Add one more player</span>}
          <button disabled={compare.length < 2} onClick={() => setShowCompare(true)} className={`rounded-full px-4 py-2 text-xs font-bold ${compare.length < 2 ? "bg-white/5 text-slate-600" : "bg-blue-600 hover:bg-blue-500"}`}>Compare</button>
        </div>
      )}

      {showCompare && <CompareView players={compare} onClose={() => setShowCompare(false)} onRemove={(i) => { setCompare((c) => c.filter((_, j) => j !== i)); setShowCompare(false); }} />}
      {simGame && <SimModal game={simGame} onClose={() => setSimGame(null)} onPickPlayer={pickFromSim} />}
    </div>
  );
}

export default App;
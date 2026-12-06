import { Suspense, lazy, useEffect, useMemo, useRef, useState } from "react";
import { ArrowUpRight, CalendarDays, FileText, Link2, Radar, Star } from "lucide-react";
const TimelineChart = lazy(() => import("./charts").then(m => ({ default: m.TimelineChart })));
const CompareChart = lazy(() => import("./charts").then(m => ({ default: m.CompareChart })));
export const ChartLoading = ({ height }) => <div className="chart-loading" style={{ height }} aria-label="Loading chart"/>;

const COMPARE_COLORS = ["#a78bfa", "#65c99b", "#e6b66d"];
const shortDate = (iso) => new Date(`${iso}T00:00:00Z`).toLocaleDateString(undefined, { month: "short", day: "numeric", timeZone: "UTC" });

/* ---------- following (kept in this browser only) ---------- */

const FOLLOW_KEY = "upstream.following";

export function useFollowing() {
  const [following, setFollowing] = useState(() => {
    try { return new Set(JSON.parse(localStorage.getItem(FOLLOW_KEY) || "[]")); } catch { return new Set(); }
  });
  const toggle = (slug) => setFollowing(prev => {
    const next = new Set(prev);
    next.has(slug) ? next.delete(slug) : next.add(slug);
    try { localStorage.setItem(FOLLOW_KEY, JSON.stringify([...next])); } catch { /* storage unavailable: keep in memory */ }
    return next;
  });
  return [following, toggle];
}

export function FollowButton({ slug, following, onToggle, label = false }) {
  const on = following.has(slug);
  return <span role="button" tabIndex={0} className={`follow ${on ? "on" : ""}`} aria-pressed={on}
    aria-label={on ? "Unfollow" : "Follow"} title={on ? "Following · click to unfollow" : "Follow this trend"}
    onClick={(e) => { e.stopPropagation(); onToggle(slug); }}
    onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); onToggle(slug); } }}>
    <Star size={14} fill={on ? "currentColor" : "none"}/>{label && <span>{on ? "Following" : "Follow"}</span>}
  </span>;
}

/* ---------- sparkline ---------- */

export function Sparkline({ values = [], width = 72, height = 22 }) {
  const pts = values.map((v, i) => [i, v]).filter(([, v]) => v !== null && v !== undefined);
  if (pts.length < 2) return <svg className="spark" width={width} height={height} aria-hidden="true"/>;
  const max = Math.max(...pts.map(([, v]) => v), 1);
  const x = (i) => (i / (values.length - 1)) * (width - 2) + 1;
  const y = (v) => height - 2 - (v / max) * (height - 4);
  const line = pts.map(([i, v]) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const last = pts[pts.length - 1];
  return <svg className="spark" width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img"
    aria-label={`Daily mentions, latest ${last[1]}`}>
    <polyline points={line} fill="none" stroke="#a78bfa" strokeWidth="1.5" strokeLinejoin="round"/>
    <circle cx={x(last[0])} cy={y(last[1])} r="2" fill="#c7baff"/>
  </svg>;
}

/* ---------- timeline in the trend detail ---------- */

export function Timeline({ days, values }) {
  const data = useMemo(() => {
    const rows = (days || []).map((d, i) => ({ day: shortDate(d), mentions: values?.[i] ?? null }));
    const first = rows.findIndex(r => r.mentions !== null);
    return first > 0 ? rows.slice(first) : rows;     // start where history starts
  }, [days, values]);
  if (!data.some(d => d.mentions !== null)) return <p className="muted">History builds up from the first collection; check back in a day or two.</p>;
  return <div className="timeline">
    <Suspense fallback={<ChartLoading height={150}/>}><TimelineChart data={data}/></Suspense>
  </div>;
}

/* ---------- compare ---------- */

export function Compare({ trends, history, following }) {
  const options = useMemo(() => [...trends].sort((a, b) => a.name.localeCompare(b.name)), [trends]);
  const defaults = useMemo(() => {
    const followed = trends.filter(t => following.has(t.slug)).map(t => t.slug);
    const top = [...trends].sort((a, b) => b.momentum - a.momentum).map(t => t.slug);
    return [...new Set([...followed, ...top])].slice(0, 3);
  }, [trends, following]);
  const [picked, setPicked] = useState(null);
  const [range, setRange] = useState(30);
  const chosen = (picked || defaults).filter(Boolean);
  const nameOf = (slug) => trends.find(t => t.slug === slug)?.name || slug;

  const days = history?.days || [];
  const firstWithData = days.findIndex((_, i) => chosen.some(slug => (history?.series?.[slug]?.[i] ?? null) !== null));
  const start = Math.max(0, days.length - range, firstWithData);
  const data = days.slice(start).map((d, i) => {
    const row = { day: shortDate(d) };
    chosen.forEach(slug => { row[nameOf(slug)] = history.series?.[slug]?.[start + i] ?? null; });
    return row;
  });
  const hasData = data.some(r => chosen.some(s => r[nameOf(s)] !== null && r[nameOf(s)] !== undefined));

  const setSlot = (i, slug) => {
    const next = [...chosen];
    next[i] = slug;
    setPicked(next.filter((s, j) => s && next.indexOf(s) === j));
  };

  return <section className="panel compare-panel">
    <div className="compare-controls">
      {[0, 1, 2].map(i => <label key={i} className="compare-slot">
        <i style={{ background: COMPARE_COLORS[i] }}/>
        <select value={chosen[i] || ""} onChange={e => setSlot(i, e.target.value)} aria-label={`Trend ${i + 1}`}>
          <option value="">{i === 0 ? "Choose a trend" : "Add a trend"}</option>
          {options.map(t => <option key={t.slug} value={t.slug}>{t.name}</option>)}
        </select>
      </label>)}
      <div className="range" role="group" aria-label="Range">
        {[14, 30, 90].map(r => <button key={r} className={range === r ? "on" : ""} onClick={() => setRange(r)}>{r}d</button>)}
      </div>
    </div>
    {hasData ? <Suspense fallback={<ChartLoading height={260}/>}><CompareChart data={data} lines={chosen.map((slug, i) => ({ key: nameOf(slug), color: COMPARE_COLORS[i] }))}/></Suspense> : <div className="empty">Daily history builds up from the first collection. Pick trends above; lines appear once there are a few days of data.</div>}
    <div className="panel-footer">Mentions per day{firstWithData > 0 && days.length - firstWithData < range ? `; history starts ${shortDate(days[firstWithData])} and grows with every collection` : ""}. It ends on the last day every source has fully reported (arXiv publishes papers a day or two after they're dated).</div>
  </section>;
}

/* ---------- discoveries ---------- */

export function Discoveries({ items }) {
  // phrase discoveries first, then groups found by meaning
  if (!items?.length) return <div className="panel empty-panel">No unlisted phrases are rising fast enough right now. A phrase shows up here when it at least triples week on week across two or more source types.</div>;
  return <div className="discovery-grid">
    {items.map(d => <article className="discovery-card" key={d.term}>
      <div className="discovery-top"><span className={`discovery-badge ${d.kind === "meaning" ? "meaning" : ""}`}><Radar size={12}/> {d.kind === "meaning" ? "Found by meaning" : "New on the radar"}</span>
        <span className="change">{d.previous_mentions ? `${d.mentions} vs ${d.previous_mentions}` : `${d.mentions} new`}</span></div>
      <strong>{d.term}</strong>
      {d.related?.length > 0 && <p className="related">Also: {d.related.join(", ")}</p>}
      <p className="discovery-sources">{d.sources.join(" · ")}</p>
      <ul>{d.items.slice(0, 3).map(i => <li key={i.id}><a href={i.url} target="_blank" rel="noreferrer">{i.title}</a><em>{i.source}</em></li>)}</ul>
    </article>)}
  </div>;
}

/* ---------- weekly reports ---------- */

function TrendLine({ t }) {
  return <li><span>{t.name}</span><b className={t.change_percent < 0 ? "down" : "up"}>{t.change_percent >= 0 ? "+" : ""}{t.change_percent}%</b></li>;
}

export function Reports({ index, loadReport, initialWeek }) {
  const [week, setWeekState] = useState(initialWeek || null);
  const setWeek = (w) => { setWeekState(w); setHash(`report-${w}`); };
  const [report, setReport] = useState(null);
  const [error, setError] = useState(false);
  const current = week || index?.[0]?.week;

  useEffect(() => {
    if (!current) return;
    let active = true;
    setReport(null); setError(false);
    loadReport(current).then(r => active && setReport(r)).catch(() => active && setError(true));
    return () => { active = false; };
  }, [current, loadReport]);

  const scrolled = useRef(false);
  useEffect(() => {   // a shared #report-<week> link: bring the report into view once it has loaded
    if (initialWeek && report?.week === initialWeek && !scrolled.current) {
      scrolled.current = true;
      document.getElementById("reports")?.scrollIntoView({ block: "start" });
    }
  }, [report, initialWeek]);

  if (!index?.length) return <div className="panel empty-panel">The first weekly report appears after the next collection. Each ISO week (Monday to Sunday) gets one, updated through the week and kept afterwards.</div>;

  const inProgress = report && new Date(`${report.period_end}T23:59:59Z`) > new Date();
  return <section className="panel report-panel">
    <div className="report-weeks" role="tablist" aria-label="Weeks">
      {index.map(r => <button key={r.week} role="tab" aria-selected={r.week === current} className={r.week === current ? "on" : ""} onClick={() => setWeek(r.week)}>
        <CalendarDays size={13}/> {r.week}
      </button>)}
    </div>
    {error && <div className="empty">Couldn't load that report.</div>}
    {!report && !error && <div className="empty">Loading…</div>}
    {report && <div className="report">
      <div className="report-head">
        <div><h3><FileText size={16}/> Week {report.week.split("-W")[1]}, {report.week.split("-W")[0]} <CopyLink hash={`report-${report.week}`}/></h3>
          <p>{shortDate(report.period_start)} – {shortDate(report.period_end)} · {report.items_total.toLocaleString()} items · {inProgress ? "in progress, updated every 6 hours" : "final"}</p></div>
      </div>
      <p className="report-summary">{report.summary}</p>
      <span className="explain-by">{report.summary_model === "evidence-summary" ? "Summary generated from the numbers below" : `Written by ${report.summary_model} from the numbers below`}</span>
      <div className="report-grid">
        <div><h4>Leading</h4><ol>{report.top_trends.map(t => <li key={t.slug}><span>{t.name}</span><b>{t.momentum}</b></li>)}</ol></div>
        <div><h4>Rising</h4>{report.risers.length ? <ul>{report.risers.map(t => <TrendLine key={t.slug} t={t}/>)}</ul> : <p className="muted">Nothing rising with 10+ mentions.</p>}</div>
        <div><h4>Cooling</h4>{report.fallers.length ? <ul>{report.fallers.map(t => <TrendLine key={t.slug} t={t}/>)}</ul> : <p className="muted">Nothing cooling with 10+ mentions.</p>}</div>
      </div>
      {(report.emerging.length > 0 || report.discoveries.length > 0) && <div className="report-grid two">
        <div><h4>Emerging signals</h4>{report.emerging.length ? <ul>{report.emerging.map(t => <li key={t.slug}><span>{t.name}</span><em>{t.signal_reason}</em></li>)}</ul> : <p className="muted">None this week.</p>}</div>
        <div><h4>New on the radar</h4>{report.discoveries.length ? <ul>{report.discoveries.map(d => <li key={d.term}><span>{d.term}</span>{d.example && <a href={d.example.url} target="_blank" rel="noreferrer">{d.example.title}</a>}</li>)}</ul> : <p className="muted">Nothing new.</p>}</div>
      </div>}
      <h4>Highlights</h4>
      <div className="report-highlights">{report.highlights.map((h, i) => <a key={i} href={h.url} target="_blank" rel="noreferrer">
        <span>{h.title}</span><em>{h.source}{h.topic ? ` · ${h.topic}` : ""}</em><ArrowUpRight size={14}/>
      </a>)}</div>
    </div>}
  </section>;
}

/* ---------- since your last visit ---------- */

const SEEN_KEY = "upstream.lastSeen";

function readSeen() {
  try { return JSON.parse(localStorage.getItem(SEEN_KEY) || "null"); } catch { return null; }
}

function baselineOf(trends, discoveries, dataTime) {
  return {
    at: dataTime,
    trends: Object.fromEntries(trends.map(t => [t.slug, { m: t.momentum, c: t.change_percent, e: t.is_emerging }])),
    radar: discoveries.map(d => d.term.toLowerCase()),
  };
}

/** Alerts computed in the browser: what changed in the data since this browser last marked it seen. */
export function useSinceLastVisit({ trends, discoveries, dataTime, following, enabled }) {
  const [seen, setSeen] = useState(readSeen);
  const save = (value) => {
    try { localStorage.setItem(SEEN_KEY, JSON.stringify(value)); } catch { /* storage unavailable */ }
    setSeen(value);
  };

  const alerts = useMemo(() => {
    if (!enabled || !seen || !dataTime || seen.at === dataTime) return [];
    const out = [];
    for (const t of trends) {
      const before = seen.trends?.[t.slug];
      const followed = following.has(t.slug);
      if (!before) continue;
      if (t.is_emerging && !before.e) {
        out.push({ key: `e:${t.slug}`, kind: "emerging", followed, trend: t, text: `${t.name} is now an emerging signal`, detail: t.signal_reason });
      } else if (followed && Math.sign(Math.round(t.change_percent)) !== Math.sign(Math.round(before.c)) && Math.abs(t.change_percent - before.c) >= 15) {
        out.push({ key: `t:${t.slug}`, kind: t.change_percent > before.c ? "up" : "down", followed, trend: t,
          text: `${t.name} turned ${t.change_percent > before.c ? "upward" : "downward"}`, detail: `${before.c >= 0 ? "+" : ""}${before.c}% → ${t.change_percent >= 0 ? "+" : ""}${t.change_percent}% week over week` });
      } else if (followed && Math.abs(t.momentum - before.m) >= 10) {
        out.push({ key: `m:${t.slug}`, kind: t.momentum > before.m ? "up" : "down", followed, trend: t,
          text: `${t.name} momentum ${t.momentum > before.m ? "rose" : "fell"} to ${t.momentum}`, detail: `It was ${before.m} when you last looked.` });
      }
    }
    const known = new Set(seen.radar || []);
    for (const d of discoveries) {
      if (!known.has(d.term.toLowerCase())) {
        out.push({ key: `r:${d.term}`, kind: "radar", followed: false, discovery: d, text: `New on the radar: ${d.term}`,
          detail: `${d.mentions} mentions this week across ${d.sources.join(", ")}` });
      }
    }
    return out.sort((a, b) => Number(b.followed) - Number(a.followed));
  }, [enabled, seen, dataTime, trends, discoveries, following]);

  // first visit, or new data with nothing worth flagging: just remember where things stand
  useEffect(() => {
    if (!enabled || !dataTime || !trends.length) return;
    if (!seen || (seen.at !== dataTime && alerts.length === 0)) save(baselineOf(trends, discoveries, dataTime));
  }, [enabled, dataTime, trends, discoveries, alerts.length]);  // eslint-disable-line react-hooks/exhaustive-deps

  const markSeen = () => save(baselineOf(trends, discoveries, dataTime));
  return { alerts, lastSeenAt: seen?.at, markSeen };
}

export function AlertsPanel({ alerts, lastSeenAt, onSeen, onOpenTrend, feedUrl }) {
  if (!alerts.length) return null;
  const since = lastSeenAt ? new Date(lastSeenAt).toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" }) : "";
  return <section className="alerts-panel" id="alerts" aria-label="Since your last visit">
    <div className="alerts-head">
      <div><strong>Since your last visit</strong>{since && <span>Data from {since} compared with now</span>}</div>
      <button onClick={onSeen}>Mark as seen</button>
    </div>
    <ul>{alerts.slice(0, 8).map(a => <li key={a.key} className={`alert-${a.kind}`}>
      {a.followed && <Star size={12} fill="currentColor" className="alert-star"/>}
      {a.trend ? <button className="alert-link" onClick={() => onOpenTrend(a.trend)}>{a.text}</button>
        : <a className="alert-link" href={a.discovery.items?.[0]?.url || "#radar"} target={a.discovery.items?.[0] ? "_blank" : undefined} rel="noreferrer">{a.text}</a>}
      {a.detail && <em>{a.detail}</em>}
    </li>)}</ul>
    {alerts.length > 8 && <p className="muted">and {alerts.length - 8} more</p>}
    {feedUrl && <p className="alerts-feed">Want these without opening the site? <a href={feedUrl} target="_blank" rel="noreferrer">Subscribe to the alerts feed (RSS)</a>.</p>}
  </section>;
}

/* ---------- shareable links ---------- */

export function hashValue(prefix) {
  const h = decodeURIComponent(window.location.hash.slice(1));
  return h.startsWith(prefix) ? h.slice(prefix.length) : null;
}

export function setHash(value) {
  const url = `${window.location.pathname}${window.location.search}${value ? `#${value}` : ""}`;
  try { window.history.replaceState(null, "", url); } catch { /* sandboxed: ignore */ }
}

export function CopyLink({ hash, label = "Copy link" }) {
  const [state, setState] = useState("idle");
  const url = `${window.location.origin}${window.location.pathname}#${hash}`;
  const copy = async (e) => {
    e.stopPropagation();
    try { await navigator.clipboard.writeText(url); setState("done"); }
    catch { setState("show"); }
    setTimeout(() => setState("idle"), 2500);
  };
  return <span className="copy-link-wrap">
    <button className="copy-link" onClick={copy}><Link2 size={13}/> {state === "done" ? "Copied" : label}</button>
    {state === "show" && <input className="copy-link-text" readOnly value={url} onFocus={e => e.target.select()} autoFocus aria-label="Link to copy"/>}
  </span>;
}

import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Activity, ArrowUpRight, Bell, Star, BookOpen, CircleHelp, Database, FileText, GitCompare, Github, Layers3, Newspaper, Radar, Radio, RefreshCw, Rss, Search, Sparkles, TrendingUp, Zap } from "lucide-react";
import { demoActivity, demoSources, demoTrends } from "./data";
const ActivityChart = lazy(() => import("./charts").then(m => ({ default: m.ActivityChart })));
import { AlertsPanel, ChartLoading, Compare, CopyLink, Discoveries, FollowButton, Reports, Sparkline, Timeline, hashValue, setHash, useFollowing, useSinceLastVisit } from "./features";

const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
// Only look for a backend when the page itself is local (or an API URL was configured at build time).
// On the hosted site, a request to 127.0.0.1 makes browsers ask for "local network access" and the
// page would sit waiting on that prompt, so it goes straight to the published snapshot instead.
const LOCAL_PAGE = ["localhost", "127.0.0.1", "[::1]", ""].includes(window.location.hostname);
const TRY_API = Boolean(import.meta.env.VITE_API_URL) || LOCAL_PAGE;
const API_TIMEOUT_MS = 4000;
// Written every 6 hours by .github/workflows/collect.yml; used when the API isn't reachable.
const SNAPSHOT = import.meta.env.VITE_SNAPSHOT_URL || "../data/snapshot.json";
const SNAP_DIR = SNAPSHOT.replace(/\/[^/]*$/, "");
const FOLLOWING = "★ Following";

const pad = (n) => String(n ?? 0).padStart(2, "0");
const signed = (n) => `${n >= 0 ? "+" : ""}${n}%`;
const SOURCE_ICONS = { "Hacker News": Newspaper, GitHub: Github, arXiv: BookOpen, RSS: Rss };

function ago(iso) {
  if (!iso) return "";
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.round(hours / 24)}d ago`;
}

async function getJSON(path, options = {}) {
  const controller = new AbortController();
  const slow = options.method === "POST";      // collecting can take minutes
  const timer = slow ? null : setTimeout(() => controller.abort(), API_TIMEOUT_MS);
  const response = await fetch(`${API}${path}`, { ...options, signal: controller.signal }).finally(() => timer && clearTimeout(timer));
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `${response.status} ${response.statusText}`);
  }
  return response.json();
}

function Explanation({ text, citations }) {
  const parts = text.split(/(\[\d+\])/g);
  return <p className="explanation">{parts.map((part, i) => {
    const m = part.match(/^\[(\d+)\]$/);
    const item = m && citations[Number(m[1]) - 1];
    return item ? <a key={i} className="cite" href={item.url} target="_blank" rel="noreferrer" title={item.title}>{m[1]}</a> : part;
  })}</p>;
}

function Stat({ label, value, note, icon: Icon }) {
  return <div className="stat-card">
    <div className="stat-top"><span>{label}</span><Icon size={17} /></div>
    <div className="stat-value">{value}</div>
    <div className="stat-note">{note}</div>
  </div>;
}

function SourceIcon({ source, size = 17 }) {
  const Icon = SOURCE_ICONS[source] || Radio;
  return <Icon size={size} />;
}

function App() {
  const [trends, setTrends] = useState(demoTrends);
  const [sources, setSources] = useState(demoSources);
  const [activity, setActivity] = useState(demoActivity);
  const [stats, setStats] = useState(null);
  const [mode, setMode] = useState("connecting"); // connecting | offline | snapshot | demo | live
  const [snapshot, setSnapshot] = useState(null);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("All categories");
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [collecting, setCollecting] = useState(false);
  const [lastRun, setLastRun] = useState(null);
  const [history, setHistory] = useState(null);
  const [discoveries, setDiscoveries] = useState([]);
  const [reportIndex, setReportIndex] = useState([]);
  const [following, toggleFollow] = useFollowing();

  const load = useCallback(async () => {
    try {
      if (!TRY_API) throw new Error("hosted page: use the snapshot");
      const [statsData, trendData, sourceData, activityData] = await Promise.all([
        getJSON("/api/stats"), getJSON("/api/trends"), getJSON("/api/sources?limit=12"), getJSON("/api/activity?days=7")
      ]);
      setStats(statsData);
      setTrends(trendData);
      setSources(sourceData);
      setActivity(activityData);
      setMode(statsData.data_mode);
      // newer endpoints: an older backend without them just leaves these sections empty
      getJSON("/api/history?days=90").then(setHistory).catch(() => {});
      getJSON("/api/discoveries").then(setDiscoveries).catch(() => {});
      getJSON("/api/reports").then(setReportIndex).catch(() => {});
    } catch {
      try {
        const snap = await fetch(SNAPSHOT, { cache: "no-cache" }).then(r => { if (!r.ok) throw new Error(); return r.json(); });
        if (snap.stats?.data_mode !== "live") throw new Error("snapshot has no live data");
        setSnapshot(snap);
        setStats(snap.stats);
        setTrends(snap.trends);
        setSources(snap.sources);
        setActivity(snap.activity);
        setHistory(snap.history || null);
        setDiscoveries(snap.discoveries || []);
        setMode("snapshot");
        fetch(`${SNAP_DIR}/reports/index.json`, { cache: "no-cache" }).then(r => (r.ok ? r.json() : [])).then(setReportIndex).catch(() => {});
      } catch {
        setMode("offline");
      }
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  // Shareable links: #trend-<slug> opens that trend, #report-<week> scrolls to that report.
  const [initialWeek] = useState(() => hashValue("report-"));
  useEffect(() => {
    if (mode === "connecting") return;
    const openFromHash = () => {
      const slug = hashValue("trend-");
      if (slug) { const t = trends.find(x => x.slug === slug); if (t) setSelected(t); }
    };
    openFromHash();
    window.addEventListener("hashchange", openFromHash);
    return () => window.removeEventListener("hashchange", openFromHash);
  }, [mode, trends]);  // eslint-disable-line react-hooks/exhaustive-deps

  const wasOpen = useRef(false);
  useEffect(() => {
    if (selected?.slug) { setHash(`trend-${selected.slug}`); wasOpen.current = true; }
    else if (wasOpen.current) { wasOpen.current = false; if (hashValue("trend-")) setHash(""); }   // only after a close, never on first load
  }, [selected]);

  useEffect(() => {
    if (!selected) return;
    const onKey = (e) => { if (e.key === "Escape") setSelected(null); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selected]);

  useEffect(() => {
    setDetail(null);
    if (!selected || mode === "offline") return;
    if (mode === "snapshot") { setDetail(snapshot?.details?.[selected.id] || { evidence: [], citations: [] }); return; }
    let active = true;
    getJSON(`/api/trends/${selected.id}`).then(d => active && setDetail(d)).catch(() => {});
    return () => { active = false; };
  }, [selected, mode, snapshot]);

  const loadReport = useCallback((week) => (mode === "snapshot"
    ? fetch(`${SNAP_DIR}/reports/${encodeURIComponent(week)}.json`, { cache: "no-cache" }).then(r => { if (!r.ok) throw new Error(); return r.json(); })
    : getJSON(`/api/reports/${encodeURIComponent(week)}`)), [mode]);

  async function collectNow() {
    setCollecting(true);
    setLastRun(null);
    try {
      const runs = await getJSON("/api/collect", { method: "POST" });
      setLastRun({ runs });
      await load();
    } catch (error) {
      setLastRun({ error: error.message });
    } finally {
      setCollecting(false);
    }
  }

  const live = mode === "live" || mode === "snapshot";
  const canCollect = mode === "live" || mode === "demo";
  const ranked = useMemo(() => [...trends].sort((a, b) => b.momentum - a.momentum), [trends]);
  const rankOf = useMemo(() => new Map(ranked.map((t, i) => [t.id, i + 1])), [ranked]);
  const emerging = useMemo(() => trends.filter(t => t.is_emerging).sort((a, b) => b.change_percent - a.change_percent), [trends]);
  const fastestRising = useMemo(() => trends.reduce((best, t) => (!best || t.change_percent > best.change_percent ? t : best), null), [trends]);
  const totalSignals = activity.reduce((sum, d) => sum + d.signals, 0);

  const categories = ["All categories", ...(live ? [FOLLOWING] : []), ...new Set(trends.map(t => t.category))];
  const filtered = useMemo(() => ranked.filter(t =>
    (category === "All categories" || t.category === category || (category === FOLLOWING && following.has(t.slug))) &&
    `${t.name} ${t.category} ${t.summary}`.toLowerCase().includes(query.toLowerCase())
  ), [ranked, category, query, following]);
  const timelineDays = history?.days?.slice(-30);
  const dataTime = mode === "snapshot" ? snapshot?.generated_at : stats?.last_collected_at;
  const { alerts, lastSeenAt, markSeen } = useSinceLastVisit({ trends, discoveries, dataTime, following, enabled: live });
  // Updates run every 6 hours; past 12 (two missed runs) the page says so instead of quietly showing old data.
  const ageHours = dataTime ? (Date.now() - new Date(dataTime).getTime()) / 3600000 : 0;
  const stale = mode === "snapshot" && ageHours > 12;
  const feedUrl = mode === "snapshot" ? new URL(`${SNAP_DIR}/alerts.xml`, window.location.href).href : null;

  const pill = { connecting: "Connecting", offline: "Offline · sample data", snapshot: `Snapshot · ${ago(snapshot?.generated_at)}`, demo: "Connected · demo data", live: "Live data" }[mode];
  const signalsValue = stats ? stats.signals_collected : trends.reduce((s, t) => s + (t.mentions || 0), 0);
  const sourceCount = stats ? stats.data_sources : new Set(sources.map(s => s.source)).size;

  const notice = {
    connecting: ["Connecting to the API…", "Loading the latest signals."],
    offline: ["You're viewing the bundled sample data.", "The UPSTREAM API isn't reachable from here. Run the backend locally and click Collect now to pull live Hacker News, RSS, arXiv and GitHub data."],
    demo: ["Connected — no live data yet.", "Scores below are illustrative. Click Collect now to pull real posts, papers and repos; the first collection replaces the sample data."],
    live: ["Live signals.", `Momentum is measured from collected mentions: the last 7 days against the 7 before. Last collected ${ago(stats?.last_collected_at) || "—"}.`],
    snapshot: ["Live snapshot.", `Real data from Hacker News, RSS, arXiv and GitHub, collected automatically every 6 hours. This copy was made ${ago(snapshot?.generated_at)}; run the backend locally to collect on demand.`],
  }[mode];

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><Radio size={20}/></div><div><strong>UPSTREAM</strong><span>INTELLIGENCE</span></div></div>
      <div className="nav-label">DASHBOARD</div>
      <nav>
        <a className="nav-item active" href="#top"><Layers3 size={17}/> Overview</a>
        <a className="nav-item" href="#signals"><Zap size={17}/> Emerging signals</a>
        <a className="nav-item" href="#trends"><TrendingUp size={17}/> Trend explorer</a>
        <a className="nav-item" href="#compare"><GitCompare size={17}/> Compare</a>
        <a className="nav-item" href="#radar"><Radar size={17}/> New on the radar</a>
        <a className="nav-item" href="#reports"><FileText size={17}/> Weekly reports</a>
        <a className="nav-item" href="#sources"><Database size={17}/> Sources</a>
      </nav>
      <div className="sidebar-bottom">
        {live && <div className="upgrade-card"><Star size={17}/><strong>{following.size ? `Following ${following.size} trend${following.size === 1 ? "" : "s"}` : "Follow trends you care about"}</strong><p>{following.size ? "Changes to them show up under Since your last visit. Saved in this browser." : "Tap the star on any trend. No account needed; it's saved in this browser."}</p></div>}
        <a className="nav-item" href="../methodology/"><FileText size={17}/> Methodology</a>
        <a className="nav-item" href="../"><CircleHelp size={17}/> About UPSTREAM</a>
        <div className="profile"><div className="avatar"><RefreshCw size={13}/></div><div><strong>{live ? `Data updated ${ago(dataTime) || "recently"}` : "Sample data"}</strong><span>{mode === "snapshot" ? "Refreshes every 6 hours" : mode === "live" ? "Your local collection" : "No live data loaded"}</span></div>{feedUrl && <a className="profile-feed" href={feedUrl} target="_blank" rel="noreferrer" title="Alerts feed (RSS)" aria-label="Alerts feed (RSS)"><Bell size={14}/></a>}</div>
      </div>
    </aside>

    <main className="main" id="top">
      <header className="topbar">
        <div className="breadcrumb">UPSTREAM <span>/</span> <b>Overview</b></div>
        <div className="top-actions">
          {alerts.length > 0 && <a className="bell" href="#alerts" aria-label={`${alerts.length} new since your last visit`}><Bell size={16}/><b>{alerts.length}</b></a>}
          <span className={`api-pill ${live ? "online" : ""}`}><i/> {pill}</span>
          {canCollect && <button className="collect-button" onClick={collectNow} disabled={collecting}>
            <RefreshCw size={15} className={collecting ? "spin" : ""}/> {collecting ? "Collecting…" : "Collect now"}
          </button>}
        </div>
      </header>

      <section className="content">
        <div className="welcome-row">
          <div><div className="eyebrow"><span className="eyebrow-line"/> TECHNOLOGY INTELLIGENCE</div><h1>See what's <em>emerging.</em></h1><p className="subtitle">A clearer view of the ideas gaining momentum across technology.</p></div>
          <div className="date-button"><Activity size={15}/> Last 7 days vs previous 7</div>
        </div>

        <div className={`notice ${live ? "notice-live" : ""}`}><div className="notice-icon"><Sparkles size={17}/></div><div><strong>{notice[0]}</strong><span>{notice[1]}</span></div><span className="demo-tag">{live ? "LIVE" : "PREVIEW"}</span></div>

        {stale && <div className="notice notice-stale" role="status"><div className="notice-icon"><RefreshCw size={17}/></div><div><strong>This data is {Math.round(ageHours)} hours old.</strong><span>Updates normally run every 6 hours; GitHub sometimes delays or skips scheduled runs. The numbers below are from {new Date(dataTime).toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" })}.</span></div></div>}

        <AlertsPanel alerts={alerts} lastSeenAt={lastSeenAt} onSeen={markSeen} onOpenTrend={setSelected} feedUrl={feedUrl}/>

        {lastRun && <div className={`run-result ${lastRun.error ? "bad" : ""}`}>
          {lastRun.error ? `Collection failed: ${lastRun.error}` : lastRun.runs.map(r => <span key={r.id}><b>{r.source}</b> {r.error ? `failed — ${r.error}` : `${r.new_items} new of ${r.fetched}`}</span>)}
        </div>}

        <div className="stats-grid">
          <Stat label="Tracked trends" value={pad(trends.length)} note={live ? "Topics with recent mentions" : "Starter dataset"} icon={TrendingUp}/>
          <Stat label="Signals collected" value={signalsValue.toLocaleString()} note={live ? "Posts, papers and repos stored" : "Illustrative total"} icon={Radio}/>
          <Stat label={live ? "Emerging signals" : "Fastest rising"} value={live ? pad(emerging.length) : (fastestRising?.name || "—")} note={live ? (emerging[0]?.name || "None flagged this week") : `${signed(fastestRising?.change_percent ?? 0)} demo growth`} icon={Zap}/>
          <Stat label="Data sources" value={pad(sourceCount)} note={live ? (stats?.source_names || []).join(" · ") : "Live integrations ready"} icon={Database}/>
        </div>

        <div className="section-heading" id="signals"><div><div className="eyebrow">EARLY WARNING</div><h2>Emerging signals</h2><p>Small but accelerating: at least doubling week on week, across two or more source types.</p></div></div>
        <div className="signals-grid">
          {live && emerging.slice(0, 6).map(t => <button className="signal-card" key={t.id} onClick={() => setSelected(t)}>
            <div className="signal-top"><span className="signal-badge"><Zap size={12}/> Emerging</span><span className="change">{signed(t.change_percent)}</span></div>
            <strong>{t.name}</strong>
            <p>{t.signal_reason}</p>
          </button>)}
          {live && emerging.length === 0 && <div className="panel empty-panel">Nothing is accelerating fast enough to flag right now. Signals appear when a topic at least doubles its mentions across two or more source types.</div>}
          {!live && <div className="panel empty-panel">Emerging signals are calculated from live data. {mode === "demo" ? "Click Collect now to start." : "Run the backend locally to see them."}</div>}
        </div>

        <div className="section-heading" id="trends"><div><div className="eyebrow">THE LANDSCAPE</div><h2>Momentum leaderboard</h2><p>Volume, growth and spread across sources, scored 0–100.</p></div></div>

        <div className="main-grid">
          <section className="panel trend-panel">
            <div className="panel-header"><div><h3>All trends</h3><p>{live ? "Measured from collected mentions" : "Illustrative momentum scores"} · 0–100</p></div><span className="live-label"><i className={live ? "on" : ""}/> {live ? "LIVE" : "DEMO"}</span></div>
            <div className="filters"><div className="search-box"><Search size={16}/><input placeholder="Search trends..." value={query} onChange={e=>setQuery(e.target.value)}/></div><select value={category} onChange={e=>setCategory(e.target.value)}>{categories.map(c=><option key={c}>{c}</option>)}</select></div>
            <div className="trend-list">
              {filtered.map((trend)=><div role="button" tabIndex={0} className={`trend-row ${selected?.id === trend.id ? "selected" : ""}`} key={trend.id}
                onClick={()=>setSelected(trend)} onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSelected(trend); } }}>
                <div className="rank">{pad(rankOf.get(trend.id))}</div>
                <div className="trend-info"><strong>{trend.name}{trend.is_emerging && <Zap size={12} className="row-zap"/>}</strong><span>{trend.category} · {trend.mentions.toLocaleString()} mentions</span></div>
                {live && <Sparkline values={trend.series || []}/>}
                <div className="momentum"><div className="momentum-track"><div style={{width:`${trend.momentum}%`}}/></div><strong>{trend.momentum}</strong></div>
                <div className={`change ${trend.change_percent < 0 ? "down" : ""}`}>{signed(trend.change_percent)}</div>
                {live ? <FollowButton slug={trend.slug} following={following} onToggle={toggleFollow}/> : <ArrowUpRight className="row-arrow" size={16}/>}
              </div>)}
              {filtered.length === 0 && <div className="empty">{category === FOLLOWING ? "You're not following any trends yet. Tap the star on a trend to follow it; it's remembered in this browser." : trends.length ? "No trends match that search." : "No topics mentioned yet. Try collecting again later."}</div>}
            </div>
            <div className="panel-footer">{live ? "Mentions are matched against a curated topic list. Rising phrases that aren't on it appear under New on the radar." : "Scores are placeholders until the first live collection."}</div>
          </section>

          <section className="panel chart-panel">
            <div className="panel-header"><div><h3>Signal activity</h3><p>Items published per day, last 7 days</p></div><span className="chart-icon"><Activity size={17}/></span></div>
            <div className="chart-total"><strong>{totalSignals.toLocaleString()}</strong><span>{live ? "signals" : "sample signals"}</span></div>
            <div className="chart-wrap"><Suspense fallback={<ChartLoading height="100%"/>}><ActivityChart data={activity}/></Suspense></div>
            <div className="chart-caption"><span><i/> Collected signals</span><span>{live ? "Live series" : "Sample series"}</span></div>
          </section>
        </div>

        <div className="section-heading" id="compare"><div><div className="eyebrow">SIDE BY SIDE</div><h2>Compare trends</h2><p>Daily mentions for up to three trends. Followed trends are picked first.</p></div></div>
        {live ? <Compare trends={trends} history={history} following={following}/> : <div className="panel empty-panel section-gap">Comparisons use the daily history from live collections.</div>}

        <div className="section-heading" id="radar"><div><div className="eyebrow">DISCOVERY</div><h2>New on the radar</h2><p>Phrases rising fast across sources that aren't on the topic list yet: candidates for new trends.</p></div></div>
        {live ? <Discoveries items={discoveries}/> : <div className="panel empty-panel section-gap">Discoveries are found in live data.</div>}

        <div className="section-heading" id="reports"><div><div className="eyebrow">WEEKLY</div><h2>Weekly reports</h2><p>One per week: what led, what moved, what's new, and the best of each source.</p></div></div>
        {live ? <Reports index={reportIndex} loadReport={loadReport} initialWeek={initialWeek}/> : <div className="panel empty-panel section-gap">Weekly reports are written from live data.</div>}

        <div className="section-heading source-heading" id="sources"><div><div className="eyebrow">EVIDENCE</div><h2>Recent discoveries</h2><p>The latest posts, papers and repos behind the trends.</p></div></div>
        <section className="panel sources-panel">
          {sources.map((item,i)=><a className="source-row" href={item.url} target="_blank" rel="noreferrer" key={item.id || i}>
            <div className="source-type"><SourceIcon source={item.source}/></div>
            <div className="source-info"><strong>{item.title}</strong><span>{item.source}{item.topic && <><b>·</b>{item.topic}</>}{item.published_at && live && <><b>·</b>{ago(item.published_at)}</>}{item.engagement > 0 && <><b>·</b>{item.engagement.toLocaleString()} {item.source === "GitHub" ? "stars" : "points"}</>}</span></div>
            <ArrowUpRight size={16} className="source-arrow"/>
          </a>)}
          {sources.length === 0 && <div className="empty">No items yet.</div>}
        </section>
        <footer>UPSTREAM <span>·</span> Built to find signal in the noise.{feedUrl && <> <span>·</span> <a className="footer-feed" href={feedUrl} target="_blank" rel="noreferrer">Alerts feed (RSS)</a> <span>·</span> <a className="footer-feed" href="https://github.com/abhiramiramadas/upstream#open-data" target="_blank" rel="noreferrer">Download the data (CSV)</a></>} <span>·</span> <a className="footer-feed" href="https://github.com/abhiramiramadas/upstream/issues/new?template=signal-feedback.yml" target="_blank" rel="noreferrer">Report a wrong signal</a> <span className="footer-right">{live ? `Updated ${ago(stats?.last_collected_at)}` : "Sample data"}</span></footer>
      </section>
    </main>

    {selected && <div className="modal-backdrop" onClick={()=>setSelected(null)}><div className="detail-modal" onClick={e=>e.stopPropagation()} role="dialog" aria-modal="true" aria-label={selected.name}>
      <button className="modal-close" aria-label="Close" onClick={()=>setSelected(null)}>×</button>
      <div className="eyebrow">{selected.is_emerging ? "EMERGING SIGNAL" : "TREND INTELLIGENCE"}</div>
      <h2>{selected.name}</h2>
      <p className="modal-category">{selected.category}{live && <FollowButton slug={selected.slug} following={following} onToggle={toggleFollow} label/>}{live && selected.slug && <CopyLink hash={`trend-${selected.slug}`}/>}</p>
      <p>{selected.summary}</p>
      {selected.is_emerging && <div className="notice modal-notice"><Zap size={17}/><span>Flagged because: {selected.signal_reason}.</span></div>}
      {live && detail?.explanation && <div className="explain-box">
        <h3>Why it's moving</h3>
        <Explanation text={detail.explanation} citations={detail.citations || []}/>
        <span className="explain-by">{detail.explanation_model === "evidence-summary" ? "Summary of the evidence · no AI model configured" : `Written by ${detail.explanation_model} from the evidence below · numbers link to sources`}</span>
      </div>}
      <div className="modal-metrics">
        <div><strong>{selected.momentum}/100</strong><span>{live ? "Momentum" : "Demo momentum"}</span></div>
        <div><strong>{selected.mentions.toLocaleString()}</strong><span>{live ? `Mentions this week · ${selected.source_count} source type${selected.source_count === 1 ? "" : "s"}` : "Illustrative mentions"}</span></div>
        <div><strong>{signed(selected.change_percent)}</strong><span>{live ? (selected.compared_mentions || selected.previous_mentions ? `Growth · ${selected.compared_mentions} vs ${selected.previous_mentions} in sources with two weeks of history` : "Growth · not enough history yet") : "Demo growth"}</span></div>
      </div>
      {live && <div className="evidence">
        <h3>Daily mentions, last 30 days</h3>
        <Timeline days={timelineDays} values={detail?.series || selected.series}/>
      </div>}
      {live && <div className="evidence">
        <h3>Evidence</h3>
        {!detail && <p className="muted">Loading sources…</p>}
        {detail?.evidence.map(item => <a key={item.id} href={item.url} target="_blank" rel="noreferrer" className="evidence-row">
          <SourceIcon source={item.source} size={15}/><span><strong>{item.title}</strong><em>{item.source} · {ago(item.published_at)}{item.via === "meaning" && <b className="via" title="No topic keywords, but close in meaning to items that have them">matched by meaning</b>}</em></span>
        </a>)}
        {detail && detail.evidence.length === 0 && <p className="muted">No stored items mention this topic yet.</p>}
      </div>}
      {!live && <div className="notice modal-notice"><Sparkles size={17}/><span>This is starter content. Collect live data to see the real posts, papers and repos behind each trend.</span></div>}
    </div></div>}
  </div>;
}

export default App;

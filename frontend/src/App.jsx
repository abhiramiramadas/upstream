import { useEffect, useMemo, useState } from "react";
import { Activity, ArrowUpRight, Bell, Bookmark, ChevronDown, CircleHelp, Compass, Database, Github, Layers3, Search, Sparkles, TrendingUp, Radio, RefreshCw } from "lucide-react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { activity, demoSources, demoTrends } from "./data";

const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

const pad = (n) => String(n).padStart(2, "0");
const signed = (n) => `${n >= 0 ? "+" : ""}${n}%`;

function Stat({ label, value, note, icon: Icon }) {
  return <div className="stat-card">
    <div className="stat-top"><span>{label}</span><Icon size={17} /></div>
    <div className="stat-value">{value}</div>
    <div className="stat-note">{note}</div>
  </div>;
}

function App() {
  const [trends, setTrends] = useState(demoTrends);
  const [sources, setSources] = useState(demoSources);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("All categories");
  const [selected, setSelected] = useState(null);
  const [apiState, setApiState] = useState("Connecting");
  const [lastUpdated, setLastUpdated] = useState("Demo dataset");

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [health, trendResponse, sourceResponse] = await Promise.all([
          fetch(`${API}/api/health`),
          fetch(`${API}/api/trends`),
          fetch(`${API}/api/sources`)
        ]);
        if (!health.ok || !trendResponse.ok || !sourceResponse.ok) throw new Error("API unavailable");
        const [healthData, trendData, sourceData] = await Promise.all([
          health.json(), trendResponse.json(), sourceResponse.json()
        ]);
        if (!active) return;
        setTrends(trendData);
        setSources(sourceData);
        setApiState(healthData.status === "ok" ? "Connected" : "Unavailable");
        setLastUpdated("Sample data · awaiting live collectors");
      } catch {
        if (active) setApiState("Demo mode");
      }
    }
    load();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!selected) return;
    const onKey = (e) => { if (e.key === "Escape") setSelected(null); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selected]);

  const ranked = useMemo(() => [...trends].sort((a, b) => b.momentum - a.momentum), [trends]);
  const rankOf = useMemo(() => new Map(ranked.map((t, i) => [t.id, i + 1])), [ranked]);
  const fastestRising = useMemo(() => trends.reduce((best, t) => (!best || t.change_percent > best.change_percent ? t : best), null), [trends]);
  const totalMentions = trends.reduce((sum, t) => sum + (t.mentions || 0), 0);
  const totalSignals = activity.reduce((sum, d) => sum + d.signals, 0);
  const sourceCount = new Set(sources.map(s => s.source)).size;

  const categories = ["All categories", ...new Set(trends.map(t => t.category))];
  const filtered = useMemo(() => ranked.filter(t =>
    (category === "All categories" || t.category === category) &&
    `${t.name} ${t.category} ${t.summary}`.toLowerCase().includes(query.toLowerCase())
  ), [ranked, category, query]);

  const openTrend = (trend) => setSelected(trend);

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><Radio size={20}/></div><div><strong>UPSTREAM</strong><span>INTELLIGENCE</span></div></div>
      <div className="workspace"><div className="workspace-dot"/> Personal workspace <ChevronDown size={14}/></div>
      <div className="nav-label">WORKSPACE</div>
      <nav>
        <a className="nav-item active" href="#"><Layers3 size={17}/> Overview</a>
        <a className="nav-item" href="#trends"><TrendingUp size={17}/> Trend explorer</a>
        <a className="nav-item" href="#sources"><Database size={17}/> Sources</a>
        <a className="nav-item"><Bookmark size={17}/> Saved trends</a>
      </nav>
      <div className="nav-label second">DISCOVER</div>
      <nav>
        <a className="nav-item"><Compass size={17}/> Research areas</a>
        <a className="nav-item"><Activity size={17}/> Weekly brief</a>
      </nav>
      <div className="sidebar-bottom">
        <div className="upgrade-card"><Sparkles size={17}/><strong>Intelligence, not noise.</strong><p>Follow the signals shaping tomorrow.</p></div>
        <a className="nav-item"><CircleHelp size={17}/> Documentation</a>
        <div className="profile"><div className="avatar">U</div><div><strong>UPSTREAM user</strong><span>Local preview</span></div><ChevronDown size={14}/></div>
      </div>
    </aside>

    <main className="main">
      <header className="topbar">
        <div className="breadcrumb">Workspace <span>/</span> <b>Overview</b></div>
        <div className="top-actions"><span className={`api-pill ${apiState === "Connected" ? "online" : ""}`}><i/> API {apiState}</span><button className="icon-button" aria-label="Notifications"><Bell size={18}/></button><div className="avatar small">U</div></div>
      </header>

      <section className="content">
        <div className="welcome-row">
          <div><div className="eyebrow"><span className="eyebrow-line"/> TECHNOLOGY INTELLIGENCE</div><h1>See what's <em>emerging.</em></h1><p className="subtitle">A clearer view of the ideas gaining momentum across technology.</p></div>
          <button className="date-button"><Activity size={15}/> Last 7 days <ChevronDown size={14}/></button>
        </div>

        <div className="notice"><div className="notice-icon"><Sparkles size={17}/></div><div><strong>Welcome to your signal desk.</strong><span>You're viewing illustrative starter data. Live source collection and measured trend scores are coming in the next milestone.</span></div><span className="demo-tag">PREVIEW</span></div>

        <div className="stats-grid">
          <Stat label="Tracked trends" value={pad(trends.length)} note="Starter dataset" icon={TrendingUp}/>
          <Stat label="Signals collected" value={totalMentions.toLocaleString()} note="Illustrative total" icon={Radio}/>
          <Stat label="Fastest rising" value={fastestRising?.name || "—"} note={fastestRising ? `${signed(fastestRising.change_percent)} demo growth` : "No data yet"} icon={ArrowUpRight}/>
          <Stat label="Data sources" value={pad(sourceCount)} note="Live integrations pending" icon={Database}/>
        </div>

        <div className="section-heading" id="trends"><div><div className="eyebrow">THE LANDSCAPE</div><h2>Emerging trends</h2><p>Topics worth paying attention to.</p></div><button className="text-button">Explore all <ArrowUpRight size={15}/></button></div>

        <div className="main-grid">
          <section className="panel trend-panel">
            <div className="panel-header"><div><h3>Momentum leaderboard</h3><p>Illustrative momentum scores · 0–100</p></div><span className="live-label"><i/> DEMO</span></div>
            <div className="filters"><div className="search-box"><Search size={16}/><input placeholder="Search trends..." value={query} onChange={e=>setQuery(e.target.value)}/></div><select value={category} onChange={e=>setCategory(e.target.value)}>{categories.map(c=><option key={c}>{c}</option>)}</select></div>
            <div className="trend-list">
              {filtered.map((trend)=><button className={`trend-row ${selected?.id === trend.id ? "selected" : ""}`} key={trend.id} onClick={()=>openTrend(trend)}>
                <div className="rank">{pad(rankOf.get(trend.id))}</div>
                <div className="trend-info"><strong>{trend.name}</strong><span>{trend.category}</span></div>
                <div className="momentum"><div className="momentum-track"><div style={{width:`${trend.momentum}%`}}/></div><strong>{trend.momentum}</strong></div>
                <div className="change">{signed(trend.change_percent)}</div>
                <ArrowUpRight className="row-arrow" size={16}/>
              </button>)}
              {filtered.length === 0 && <div className="empty">No trends match that search.</div>}
            </div>
            <div className="panel-footer">Scores are placeholders until real collection and scoring are implemented.</div>
          </section>

          <section className="panel chart-panel">
            <div className="panel-header"><div><h3>Signal activity</h3><p>Signals over the last 7 days</p></div><span className="chart-icon"><Activity size={17}/></span></div>
            <div className="chart-total"><strong>{totalSignals.toLocaleString()}</strong><span>sample signals</span></div>
            <div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><AreaChart data={activity} margin={{top:12,right:5,left:-22,bottom:0}}><defs><linearGradient id="signalFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#a78bfa" stopOpacity={0.28}/><stop offset="100%" stopColor="#a78bfa" stopOpacity={0}/></linearGradient></defs><CartesianGrid stroke="#252b3a" vertical={false}/><XAxis dataKey="day" axisLine={false} tickLine={false} tick={{fill:"#777f91",fontSize:11}}/><YAxis axisLine={false} tickLine={false} tick={{fill:"#777f91",fontSize:10}}/><Tooltip contentStyle={{background:"#151b2a",border:"1px solid #30384a",borderRadius:9,color:"#fff"}}/><Area type="monotone" dataKey="signals" stroke="#a78bfa" strokeWidth={2.5} fill="url(#signalFill)"/></AreaChart></ResponsiveContainer></div>
            <div className="chart-caption"><span><i/> Collected signals</span><span>Sample series</span></div>
          </section>
        </div>

        <div className="section-heading source-heading" id="sources"><div><div className="eyebrow">EVIDENCE</div><h2>Recent discoveries</h2><p>Source material behind the trends.</p></div><button className="text-button">Browse sources <ArrowUpRight size={15}/></button></div>
        <section className="panel sources-panel">
          {sources.map((item,i)=><a className="source-row" href={item.url} target="_blank" rel="noreferrer" key={item.id || i}><div className="source-type">{item.source === "GitHub" ? <Github size={17}/> : <Radio size={17}/>}</div><div className="source-info"><strong>{item.title}</strong><span>{item.source} <b>·</b> {item.topic}</span></div><ArrowUpRight size={16} className="source-arrow"/></a>)}
        </section>
        <footer>UPSTREAM <span>·</span> Built to find signal in the noise. <span className="footer-right">{lastUpdated}</span></footer>
      </section>
    </main>

    {selected && <div className="modal-backdrop" onClick={()=>setSelected(null)}><div className="detail-modal" onClick={e=>e.stopPropagation()}><button className="modal-close" aria-label="Close" onClick={()=>setSelected(null)}>×</button><div className="eyebrow">TREND INTELLIGENCE</div><h2>{selected.name}</h2><p className="modal-category">{selected.category}</p><p>{selected.summary}</p><div className="modal-metrics"><div><strong>{selected.momentum}/100</strong><span>Demo momentum</span></div><div><strong>{selected.mentions.toLocaleString()}</strong><span>Illustrative mentions</span></div><div><strong>{signed(selected.change_percent)}</strong><span>Demo growth</span></div></div><div className="notice modal-notice"><Sparkles size={17}/><span>This is starter content. We'll connect verifiable source evidence and real trend calculations in the next phases.</span></div></div></div>}
  </div>;
}

export default App;

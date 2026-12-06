// Recharts is most of the bundle, so every chart lives here and is loaded after the page appears.
import { Area, AreaChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const tooltipStyle = { background: "#151b2a", border: "1px solid #30384a", borderRadius: 9, color: "#fff", fontSize: 11 };
const axis = { axisLine: false, tickLine: false };

export function ActivityChart({ data }) {
  return <ResponsiveContainer width="100%" height="100%">
    <AreaChart data={data} margin={{ top: 12, right: 5, left: -22, bottom: 0 }}>
      <defs><linearGradient id="signalFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#a78bfa" stopOpacity={0.28}/><stop offset="100%" stopColor="#a78bfa" stopOpacity={0}/></linearGradient></defs>
      <CartesianGrid stroke="#252b3a" vertical={false}/>
      <XAxis dataKey="day" {...axis} tick={{ fill: "#777f91", fontSize: 11 }}/>
      <YAxis allowDecimals={false} {...axis} tick={{ fill: "#777f91", fontSize: 10 }}/>
      <Tooltip contentStyle={tooltipStyle}/>
      <Area type="monotone" dataKey="signals" stroke="#a78bfa" strokeWidth={2.5} fill="url(#signalFill)"/>
    </AreaChart>
  </ResponsiveContainer>;
}

export function TimelineChart({ data }) {
  return <ResponsiveContainer width="100%" height={150}>
    <AreaChart data={data} margin={{ top: 8, right: 4, left: -24, bottom: 0 }}>
      <defs><linearGradient id="tlFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#a78bfa" stopOpacity={0.3}/><stop offset="100%" stopColor="#a78bfa" stopOpacity={0}/></linearGradient></defs>
      <CartesianGrid stroke="#252b3a" vertical={false}/>
      <XAxis dataKey="day" {...axis} tick={{ fill: "#777f91", fontSize: 10 }} minTickGap={24}/>
      <YAxis allowDecimals={false} {...axis} tick={{ fill: "#777f91", fontSize: 10 }}/>
      <Tooltip contentStyle={tooltipStyle}/>
      <Area type="monotone" dataKey="mentions" stroke="#a78bfa" strokeWidth={2} fill="url(#tlFill)" connectNulls={false} isAnimationActive={false}/>
    </AreaChart>
  </ResponsiveContainer>;
}

export function CompareChart({ data, lines }) {
  return <ResponsiveContainer width="100%" height={260}>
    <LineChart data={data} margin={{ top: 10, right: 10, left: -18, bottom: 0 }}>
      <CartesianGrid stroke="#252b3a" vertical={false}/>
      <XAxis dataKey="day" {...axis} tick={{ fill: "#777f91", fontSize: 10 }} minTickGap={28}/>
      <YAxis allowDecimals={false} {...axis} tick={{ fill: "#777f91", fontSize: 10 }}/>
      <Tooltip contentStyle={tooltipStyle}/>
      <Legend wrapperStyle={{ fontSize: 11, color: "#aab3c3" }}/>
      {lines.map(l => <Line key={l.key} type="monotone" dataKey={l.key} stroke={l.color} strokeWidth={2}
        dot={data.length < 15} connectNulls={false} isAnimationActive={false}/>)}
    </LineChart>
  </ResponsiveContainer>;
}

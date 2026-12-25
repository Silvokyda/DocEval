"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const axis = { stroke: "var(--line-strong)", tick: { fill: "var(--muted)", fontSize: 11 }, tickLine: false } as const;
const tooltip = {
  contentStyle: { background: "var(--surface)", border: "1px solid var(--line-strong)", borderRadius: 4, fontSize: 12 },
  labelStyle: { color: "var(--ink)", fontWeight: 600 },
  itemStyle: { color: "var(--ink)" },
} as const;
const percent = (v: unknown) => (typeof v === "number" ? `${(v * 100).toFixed(1)}%` : "n/a");

export const MAX_SERIES = 8;

/** Metrics on the x axis, one bar per configuration. The metrics table beside it carries every value. */
export function CompareChart({ rows, series }: { rows: Record<string, string | number | null>[]; series: string[] }) {
  return (
    <div className="h-72">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} barGap={2} barCategoryGap="18%" margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis dataKey="metric" {...axis} />
          <YAxis domain={[0, 1]} tickFormatter={(v) => `${Math.round(v * 100)}%`} {...axis} axisLine={false} />
          <Tooltip {...tooltip} formatter={percent} cursor={{ fill: "var(--sunken)" }} />
          <Legend itemSorter={null} wrapperStyle={{ fontSize: 12 }} formatter={(v) => <span className="text-ink">{v}</span>} />
          {series.slice(0, MAX_SERIES).map((name, i) => (
            // A function keeps labels containing dots from being read as object paths.
            <Bar
              key={name}
              name={name}
              dataKey={(row) => row[name]}
              fill={`var(--series-${i + 1})`}
              maxBarSize={24}
              radius={[4, 4, 0, 0]}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export type TrendPoint = { id: string; run: string; value: number; config: string };

/** One point per experiment, oldest first. */
export function TrendChart({ points, metric }: { points: TrendPoint[]; metric: string }) {
  return (
    <div className="h-56">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 12, right: 16, left: -12, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis dataKey="id" tickFormatter={(_, i) => `#${i + 1}`} {...axis} />
          <YAxis domain={[0, 1]} tickFormatter={(v) => `${Math.round(v * 100)}%`} {...axis} axisLine={false} />
          <Tooltip
            {...tooltip}
            formatter={(v, _name, item) => [percent(v), `${metric} (${(item.payload as TrendPoint).config})`]}
            labelFormatter={(id) => points.find((p) => p.id === id)?.run}
          />
          <Line
            dataKey="value"
            stroke="var(--series-1)"
            strokeWidth={2}
            dot={{ r: 4, fill: "var(--series-1)", stroke: "var(--surface)", strokeWidth: 2 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Horizontal bars with the count written beside each one. */
export function CountBars({ rows }: { rows: { name: string; count: number }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return (
    <ul className="space-y-1.5">
      {rows.map(({ name, count }) => (
        <li key={name} className="grid grid-cols-[9.5rem_1fr_2.5rem] items-center gap-2 text-xs" title={`${name}: ${count}`}>
          <span className="truncate text-muted">{name}</span>
          <span className="h-3">
            <span className="block h-full rounded-r" style={{ width: `${(count / max) * 100}%`, background: "var(--series-1)" }} />
          </span>
          <span className="text-right font-mono tabular-nums">{count}</span>
        </li>
      ))}
    </ul>
  );
}

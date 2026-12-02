"use client";

import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, CardHeader } from "@/components/ui";
import { label } from "@/lib/format";
import type { DeploymentSummary, SeverityCount, WeekPoint } from "@/lib/types";

export const pct = (v: number | null) => (v == null ? "—" : `${Math.round(v * 1000) / 10}%`);

export function Stat({ name, value, hint }: { name: string; value: string | number; hint?: string }) {
  return (
    <div className="glass rounded-2xl p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{name}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900">{value}</p>
      {hint && <p className="text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

const short = (w: string) => new Date(w).toLocaleDateString(undefined, { day: "numeric", month: "short" });

export function WeekChart({ title, weeks, bars }: { title: string; weeks: WeekPoint[]; bars: { key: keyof WeekPoint; name: string; color: string }[] }) {
  const data = weeks.map((w) => ({ ...w, label: short(w.week) }));
  const empty = weeks.every((w) => bars.every((b) => !w[b.key]));
  return (
    <Card>
      <CardHeader title={title} />
      <div className="h-56 p-4" role="img" aria-label={`${title}, weekly`}>
        {empty ? (
          <p className="p-4 text-sm text-slate-600">Nothing recorded in the last 8 weeks.</p>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" fontSize={12} />
              <YAxis allowDecimals={false} fontSize={12} width={28} />
              <Tooltip />
              <Legend />
              {bars.map((b) => <Bar key={b.name} dataKey={b.key} name={b.name} fill={b.color} radius={[3, 3, 0, 0]} />)}
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>
    </Card>
  );
}

const SEV = { critical: "red", high: "red", medium: "amber", low: "blue", info: "slate" } as const;

export function Severities({ rows, empty }: { rows: SeverityCount[]; empty: string }) {
  if (rows.length === 0) return <p className="text-sm text-slate-600">{empty}</p>;
  return <div className="flex flex-wrap gap-2">{rows.map((r) => <Badge key={r.severity} color={SEV[r.severity as keyof typeof SEV]}>{r.open} {label(r.severity)}</Badge>)}</div>;
}

export function DeliveryHealth({ d }: { d: DeploymentSummary }) {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <Stat name="Deployments" value={d.total} hint={`${d.per_week} per week, last ${d.days} days`} />
      <Stat name="Failed or rolled back" value={d.failed} hint={`change failure rate ${pct(d.change_failure_rate)}`} />
      <Stat name="Time to restore" value={d.mean_time_to_restore_hours == null ? "—" : `${d.mean_time_to_restore_hours} h`} hint={d.restores_measured ? `average of ${d.restores_measured}` : "no restores measured"} />
    </div>
  );
}

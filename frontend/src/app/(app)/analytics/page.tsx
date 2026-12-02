"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Card, CardHeader, ErrorState, Field, PageHeader, Select, Spinner } from "@/components/ui";
import { DeliveryHealth, Severities, Stat, WeekChart, pct } from "@/components/AnalyticsParts";
import { api, ApiError } from "@/lib/api";
import { label } from "@/lib/format";
import type { ModelComparison, OrgAnalytics } from "@/lib/types";

function Models({ days }: { days: number }) {
  const q = useQuery({ queryKey: ["model-comparison", days], retry: false, queryFn: () => api<ModelComparison>("/org/analytics/models", { query: { days } }) });
  if (q.isError && q.error instanceof ApiError && q.error.status === 403) return null; // organization admins only
  if (q.isLoading) return <Spinner />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const m = q.data!;
  return (
    <Card>
      <CardHeader title="Model comparison" />
      <div className="space-y-3 overflow-x-auto p-5 text-sm">
        {m.models.length === 0 ? <p className="text-slate-600">No model calls in this period.</p> : (
          <table className="w-full whitespace-nowrap text-left [&_td]:pr-4 [&_th]:pr-4">
            <thead className="text-xs uppercase text-slate-500"><tr><th className="py-1">Model</th><th>Calls</th><th>Error rate</th><th>Invalid output</th><th>Avg latency</th><th>p95</th><th>Tokens in / out</th><th>Approved / rejected</th><th>Approval rate</th></tr></thead>
            <tbody className="divide-y divide-white/60">
              {m.models.map((x) => (
                <tr key={`${x.provider}/${x.model}`}>
                  <td className="py-2 font-medium">{x.provider}/{x.model}</td><td>{x.calls}</td><td>{pct(x.error_rate)}</td><td>{x.invalid_output}</td>
                  <td>{x.avg_latency_ms == null ? "—" : `${x.avg_latency_ms} ms`}</td><td>{x.p95_latency_ms == null ? "—" : `${x.p95_latency_ms} ms`}</td>
                  <td>{x.tokens_in} / {x.tokens_out}</td><td>{x.approved} / {x.rejected}</td><td>{pct(x.approval_rate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {m.versions.length > 0 && (
          <div>
            <p className="mb-1 font-medium">Fine-tuned versions</p>
            <ul className="space-y-1">{m.versions.map((v) => <li key={`${v.name}${v.version}`}>{v.name} {v.version} on {v.base_model} ({label(v.status)}) — {v.eval_metrics ? Object.entries(v.eval_metrics).map(([k, val]) => `${k}: ${String(val)}`).join(", ") : "no evaluation recorded"}</li>)}</ul>
          </div>
        )}
        <p className="text-xs text-slate-600">{m.note}</p>
      </div>
    </Card>
  );
}

export default function AnalyticsPage() {
  const [days, setDays] = useState(30);
  const q = useQuery({ queryKey: ["org-analytics", days], queryFn: () => api<OrgAnalytics>("/org/analytics", { query: { days } }) });
  return (
    <>
      <PageHeader title="Analytics" description="Across the projects you are a member of." action={<Field label="Period" htmlFor="days"><Select id="days" value={days} onChange={(e) => setDays(Number(e.target.value))}>{[7, 30, 90, 365].map((d) => <option key={d} value={d}>Last {d} days</option>)}</Select></Field>} />
      {q.isLoading ? <Spinner /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : (() => {
        const a = q.data!;
        const runs = Object.values(a.agent_runs).reduce((x, y) => x + y, 0);
        return (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat name="Projects" value={Object.values(a.projects_by_status).reduce((x, y) => x + y, 0)} hint={Object.entries(a.projects_by_health).map(([k, v]) => `${v} ${label(k)}`).join(", ")} />
              <Stat name="Test pass rate" value={pct(a.pass_rate)} hint={`${Object.values(a.test_executions).reduce((x, y) => x + y, 0)} recorded runs`} />
              <Stat name="Agent runs" value={runs} hint={`${a.agent_runs.succeeded ?? 0} succeeded, ${a.agent_runs.failed ?? 0} failed`} />
            </div>
            <div className="grid gap-6 lg:grid-cols-2">
              <WeekChart title="Work created and finished" weeks={a.weeks} bars={[{ key: "created", name: "Created", color: "#818cf8" }, { key: "completed", name: "Finished", color: "#34d399" }]} />
              <WeekChart title="Test results" weeks={a.weeks} bars={[{ key: "passed", name: "Passed", color: "#34d399" }, { key: "failed", name: "Failed", color: "#f87171" }]} />
            </div>
            <Card><CardHeader title="Delivery health" /><div className="p-5"><DeliveryHealth d={a.deployments} /></div></Card>
            <Card>
              <CardHeader title="Open security findings" />
              <div className="space-y-1 p-5 text-sm">
                <Severities rows={a.security_open} empty="No open findings." />
                <p className="text-xs text-slate-600">Counts only projects where you can manage security ({a.security_projects_covered}).</p>
              </div>
            </Card>
            <Models days={days} />
          </div>
        );
      })()}
    </>
  );
}

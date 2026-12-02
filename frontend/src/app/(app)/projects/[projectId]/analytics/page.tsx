"use client";

import { useQuery } from "@tanstack/react-query";
import { Badge, Card, CardHeader, ErrorState, Spinner } from "@/components/ui";
import { DeliveryHealth, Severities, Stat, WeekChart, pct } from "@/components/AnalyticsParts";
import { api } from "@/lib/api";
import { label } from "@/lib/format";
import { useProjectId } from "@/lib/hooks";
import type { ProjectAnalytics } from "@/lib/types";

export default function ProjectAnalyticsPage() {
  const id = useProjectId();
  const q = useQuery({ queryKey: ["analytics", id], queryFn: () => api<ProjectAnalytics>(`/projects/${id}/analytics`) });
  if (q.isLoading) return <Spinner />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const a = q.data!;
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat name="Work items" value={a.totals.work_items} hint={`${a.totals.finished} finished`} />
        <Stat name="Open bugs" value={a.totals.open_bugs} />
        <Stat name="Test pass rate" value={pct(a.pass_rate)} hint={`${a.totals.test_executions} recorded runs`} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <WeekChart title="Work created and finished" weeks={a.weeks} bars={[{ key: "created", name: "Created", color: "#818cf8" }, { key: "completed", name: "Finished", color: "#34d399" }]} />
        <WeekChart title="Test results" weeks={a.weeks} bars={[{ key: "passed", name: "Passed", color: "#34d399" }, { key: "failed", name: "Failed", color: "#f87171" }]} />
      </div>
      <Card>
        <CardHeader title="Delivery health (production and other environments)" />
        <div className="p-5"><DeliveryHealth d={a.deployments} /></div>
      </Card>
      <Card>
        <CardHeader title="AI agents, last 90 days" />
        <div className="overflow-x-auto p-5 text-sm">
          {a.agents.length === 0 ? <p className="text-slate-600">No agent runs yet.</p> : (
            <table className="w-full whitespace-nowrap text-left [&_td]:pr-4 [&_th]:pr-4">
              <thead className="text-xs uppercase text-slate-500"><tr><th className="py-1">Agent</th><th>Runs</th><th>Succeeded</th><th>Failed</th><th>Approved</th><th>Rejected</th><th>Approval rate</th></tr></thead>
              <tbody className="divide-y divide-white/60">{a.agents.map((g) => <tr key={g.agent_key}><td className="py-2">{label(g.agent_key)}</td><td>{g.runs}</td><td>{g.succeeded}</td><td>{g.failed}</td><td>{g.approved}</td><td>{g.rejected}</td><td>{pct(g.approval_rate)}</td></tr>)}</tbody>
            </table>
          )}
        </div>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Prediction readiness" />
          <ul className="space-y-2 p-5 text-sm">
            {a.ml.map((m) => (
              <li key={m.kind}>
                <span className="font-medium">{label(m.kind)}</span>{" "}
                <Badge color={m.reliable ? "green" : m.available ? "amber" : "slate"}>{m.reliable ? "beats baseline" : m.available ? "no better than baseline" : "not enough history"}</Badge>
                <span className="block text-xs text-slate-600">{m.examples} finished examples{m.model_error != null && ` · error ${m.model_error} vs baseline ${m.baseline_error}`}</span>
              </li>
            ))}
          </ul>
        </Card>
        {a.security && (
          <Card>
            <CardHeader title="Open security findings" />
            <div className="p-5"><Severities rows={a.security} empty="No open findings." /></div>
          </Card>
        )}
      </div>
    </div>
  );
}

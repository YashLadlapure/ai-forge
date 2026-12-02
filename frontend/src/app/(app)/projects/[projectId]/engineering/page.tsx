"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Badge, Card, CardHeader, ErrorState, Field, Select, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { label } from "@/lib/format";
import { useProjectId } from "@/lib/hooks";
import type { EngineeringMetrics, ImpactOut, Page, WorkItem } from "@/lib/types";

function Stat({ name, value, hint }: { name: string; value: string | number; hint?: string }) {
  return (
    <div className="glass rounded-2xl p-4">
      <p className="text-xs uppercase text-slate-500">{name}</p>
      <p className="text-2xl font-semibold text-slate-900">{value}</p>
      {hint && <p className="text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

function Impact({ id }: { id: string }) {
  const [entity, setEntity] = useState<"work_item" | "artifact">("work_item");
  const [target, setTarget] = useState("");
  const items = useQuery({ queryKey: ["impact-items", id], queryFn: () => api<Page<WorkItem>>(`/projects/${id}/work-items`, { query: { page_size: 100 } }) });
  const arts = useQuery({ queryKey: ["artifacts", id, "all"], queryFn: () => api<Page<{ id: string; title: string }>>(`/projects/${id}/artifacts`, { query: { page_size: 100 } }) });
  const result = useQuery({
    queryKey: ["impact", id, entity, target],
    enabled: !!target,
    queryFn: () => api<ImpactOut>(`/projects/${id}/engineering/impact`, { query: { entity, id: target } }),
  });
  const options = entity === "work_item" ? items.data?.items.map((i) => ({ id: i.id, name: `${i.key} ${i.title}` })) : arts.data?.items.map((a) => ({ id: a.id, name: a.title }));
  return (
    <Card>
      <CardHeader title="Change impact" />
      <div className="space-y-3 p-5 text-sm">
        <p className="text-slate-600">Pick something you plan to change to see what depends on it. Finished or approved dependants are flagged for review.</p>
        <div className="flex flex-wrap gap-3">
          <Field label="Kind" htmlFor="ik"><Select id="ik" value={entity} onChange={(e) => { setEntity(e.target.value as "work_item" | "artifact"); setTarget(""); }}><option value="work_item">Work item</option><option value="artifact">Artifact</option></Select></Field>
          <Field label="Item" htmlFor="it"><Select id="it" value={target} onChange={(e) => setTarget(e.target.value)} className="w-80 max-w-full"><option value="">Choose…</option>{options?.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</Select></Field>
        </div>
        {result.isLoading && target && <Spinner />}
        {result.isError && <p className="text-red-700">Could not compute impact.</p>}
        {result.data && (
          result.data.nodes.length === 0 ? <p className="text-slate-600">Nothing depends on “{result.data.root_title}”.</p> : (
            <ul className="space-y-1">
              {result.data.nodes.map((n) => (
                <li key={n.id} style={{ paddingLeft: `${(n.depth - 1) * 16}px` }}>
                  <Link href={n.entity === "work_item" ? `/projects/${id}/items/${n.id}` : `/projects/${id}/artifacts/${n.id}`} className="font-medium text-indigo-700 hover:underline">{n.key ? `${n.key} ` : ""}{n.title}</Link>
                  <span className="text-xs text-slate-500"> {n.relation} · {label(n.status)}</span> {n.needs_review && <Badge color="amber">review</Badge>}
                </li>
              ))}
            </ul>
          )
        )}
        {result.data && <p className="text-xs text-slate-500">{result.data.note}</p>}
      </div>
    </Card>
  );
}

export default function EngineeringPage() {
  const id = useProjectId();
  const q = useQuery({ queryKey: ["engineering", id], queryFn: () => api<EngineeringMetrics>(`/projects/${id}/engineering/metrics`) });
  if (q.isLoading) return <Spinner />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const m = q.data!;
  const maxPts = Math.max(1, ...m.velocity.map((v) => v.points));
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat name="Open items" value={m.open_items} hint={`${m.done_items} finished`} />
        <Stat name="Open bugs" value={m.open_bugs} hint={`${m.total_bugs} reported in total`} />
        <Stat name="Median cycle time" value={m.cycle_time.median_days != null ? `${m.cycle_time.median_days} d` : "—"} hint={m.cycle_time.completed_items ? `85% finish within ${m.cycle_time.p85_days} d (${m.cycle_time.completed_items} items)` : "No timed completions yet"} />
        <Stat name="Approvals waiting" value={m.approvals.pending} hint={m.approvals.oldest_pending_days != null ? `oldest ${m.approvals.oldest_pending_days} d` : m.approvals.median_decision_hours != null ? `median decision ${m.approvals.median_decision_hours} h` : undefined} />
      </div>
      <p className="text-xs text-slate-600">{m.cycle_time.note}</p>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Sprint delivery (story points)" />
          <div className="space-y-2 p-5 text-sm">
            {m.velocity.length === 0 && <p className="text-slate-600">No sprints yet.</p>}
            {m.velocity.map((v) => (
              <div key={v.sprint}>
                <div className="flex justify-between"><span>{v.sprint} <span className="text-xs text-slate-500">{v.status}</span></span><span className="text-slate-600">{v.done_points} of {v.points} pts · {v.done_items}/{v.items} items</span></div>
                <div className="mt-1 h-2 rounded-full bg-white/60" role="img" aria-label={`${v.done_points} of ${v.points} points done`}>
                  <div className="h-2 rounded-full bg-indigo-500" style={{ width: `${(v.points / maxPts) * 100}%`, opacity: 0.35 }}>
                    <div className="h-2 rounded-full bg-indigo-600" style={{ width: v.points ? `${(v.done_points / v.points) * 100}%` : 0 }} />
                  </div>
                </div>
              </div>
            ))}
          </div>
        </Card>
        <Card>
          <CardHeader title="Items needing attention" />
          <ul className="divide-y divide-white/60 text-sm">
            {m.at_risk.length === 0 && <li className="px-5 py-3 text-slate-600">No open item has two or more warning signs.</li>}
            {m.at_risk.map((r) => (
              <li key={r.item_id} className="px-5 py-2"><Link href={`/projects/${id}/items/${r.item_id}`} className="font-medium hover:underline">{r.key} {r.title}</Link><div className="mt-0.5 flex flex-wrap gap-1">{r.signals.map((s) => <Badge key={s} color="amber">{s}</Badge>)}</div></li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Work in progress" />
          <ul className="space-y-1 p-5 text-sm">
            {Object.keys(m.open_by_status).length === 0 && <li className="text-slate-600">Nothing open.</li>}
            {Object.entries(m.open_by_status).map(([k, v]) => <li key={k} className="flex justify-between"><span>{label(k)}</span><span>{v}</span></li>)}
          </ul>
        </Card>
        <Card>
          <CardHeader title="AI agents (last 30 days)" />
          <p className="p-5 text-sm text-slate-700">{m.agents.runs_30d} runs: {m.agents.succeeded} succeeded, {m.agents.failed} failed. <span className="text-xs text-slate-500">({m.agents.scope === "project" ? "whole project" : "your runs only"})</span></p>
        </Card>
      </div>
      <Impact id={id} />
    </div>
  );
}

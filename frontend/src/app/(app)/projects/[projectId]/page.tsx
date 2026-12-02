"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Badge, Card, CardHeader, EmptyState, ErrorState, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate, formatDateTime, label } from "@/lib/format";
import { useProject, useProjectId } from "@/lib/hooks";
import type { Activity, Overview, Page } from "@/lib/types";

export default function ProjectOverview() {
  const id = useProjectId();
  const { data: p } = useProject();
  const activity = useQuery({
    queryKey: ["activity", id, 1],
    queryFn: () => api<Page<Activity>>(`/projects/${id}/activity`, { query: { page: 1, page_size: 5 } }),
  });
  const ov = useQuery({ queryKey: ["overview", id], queryFn: () => api<Overview>(`/projects/${id}/overview`) });
  if (!p) return <Spinner />;
  const o = ov.data;
  const base = `/projects/${id}`;

  const facts: [string, string][] = [
    ["Start date", formatDate(p.start_date)],
    ["Target date", p.is_delayed ? `${formatDate(p.target_date)} (delayed)` : formatDate(p.target_date)],
    ["Team size", String(p.member_count)],
    ["My roles", p.my_roles.map(label).join(", ")],
    ["Last updated", formatDateTime(p.updated_at)],
  ];

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      {ov.isError ? (
        <div className="lg:col-span-3"><ErrorState error={ov.error} onRetry={() => ov.refetch()} /></div>
      ) : o && (
        <>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 lg:col-span-3">
            {([
              ["Open items", o.open_items, `${base}/backlog`],
              ["Done", o.done_items, `${base}/board`],
              ["Blocked", o.blocked_items, `${base}/backlog`],
              ["Pending approvals", o.pending_approvals, "/approvals"],
            ] as const).map(([k, v, href]) => (
              <Link key={k} href={href} className="glass block rounded-2xl p-4 hover:bg-white/80">
                <p className="text-2xl font-semibold text-slate-900">{v}</p>
                <p className="text-xs uppercase text-slate-500">{k}</p>
              </Link>
            ))}
          </div>
          <Card>
            <CardHeader title="Current phase" />
            <div className="space-y-2 px-5 py-4 text-sm">
              {o.current_stage ? (
                <>
                  <p className="font-medium text-slate-900">{o.current_stage}</p>
                  <Badge color={o.stage_ready ? "green" : "amber"}>{o.stage_ready ? "Ready to complete" : "Exit criteria not met"}</Badge>
                </>
              ) : <p className="text-slate-600">No phase is active.</p>}
              <p><Link className="text-indigo-700 hover:underline" href={`${base}/workflow`}>Open workflow</Link></p>
            </div>
          </Card>
          <Card>
            <CardHeader title={o.active_sprint ? `Sprint: ${o.active_sprint.name}` : "Sprint"} />
            <div className="px-5 py-4 text-sm">
              {o.active_sprint ? (
                <p>{o.active_sprint.done_count} of {o.active_sprint.item_count} items done · {o.active_sprint.points_done}/{o.active_sprint.points_total} points</p>
              ) : <p className="text-slate-600">No active sprint.</p>}
            </div>
          </Card>
          <Card>
            <CardHeader title="Workload" />
            {o.workload.length === 0 ? <p className="px-5 py-4 text-sm text-slate-600">No assigned work.</p> : (
              <ul className="divide-y divide-white/60 text-sm">
                {o.workload.map((w) => (
                  <li key={w.user_id} className="flex justify-between px-5 py-2"><span>{w.name}</span><span className="text-slate-600">{w.open} open · {w.done} done</span></li>
                ))}
              </ul>
            )}
          </Card>
          <Card className="lg:col-span-3">
            <CardHeader title="Milestones" />
            {o.milestones.length === 0 ? <p className="px-5 py-4 text-sm text-slate-600">No milestones.</p> : (
              <ul className="divide-y divide-white/60 text-sm">
                {o.milestones.map((m) => (
                  <li key={m.id} className="flex flex-wrap justify-between gap-2 px-5 py-2">
                    <span>{m.name} <span className="text-slate-500">due {formatDate(m.due_date)}</span></span>
                    <span className="text-slate-600">{m.done_count}/{m.item_count} done{m.is_overdue && " · overdue"}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      )}
      <Card className="lg:col-span-2">
        <CardHeader title="About this project" />
        <div className="space-y-4 px-5 py-4 text-sm">
          <p className="whitespace-pre-wrap text-slate-700">{p.description || "No description yet."}</p>
          <dl className="grid grid-cols-2 gap-3 border-t border-slate-100 pt-4 sm:grid-cols-3">
            {facts.map(([k, v]) => (
              <div key={k}>
                <dt className="text-xs uppercase text-slate-500">{k}</dt>
                <dd className="mt-0.5 text-slate-900">{v}</dd>
              </div>
            ))}
          </dl>
        </div>
      </Card>
      <Card>
        <CardHeader title="Recent activity" />
        {activity.isLoading ? (
          <Spinner />
        ) : activity.isError ? (
          <ErrorState error={activity.error} onRetry={() => activity.refetch()} />
        ) : activity.data!.items.length === 0 ? (
          <EmptyState title="No activity yet" />
        ) : (
          <ul className="divide-y divide-slate-100">
            {activity.data!.items.map((a) => (
              <li key={a.id} className="px-5 py-3 text-sm">
                <p>{a.summary}</p>
                <time className="text-xs text-slate-500">{formatDateTime(a.created_at)}</time>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

"use client";

import { useQuery } from "@tanstack/react-query";
import { Card, CardHeader, EmptyState, ErrorState, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate, formatDateTime, label } from "@/lib/format";
import { useProject, useProjectId } from "@/lib/hooks";
import type { Activity, Page } from "@/lib/types";

export default function ProjectOverview() {
  const id = useProjectId();
  const { data: p } = useProject();
  const activity = useQuery({
    queryKey: ["activity", id, 1],
    queryFn: () => api<Page<Activity>>(`/projects/${id}/activity`, { query: { page: 1, page_size: 5 } }),
  });
  if (!p) return <Spinner />;

  const facts: [string, string][] = [
    ["Start date", formatDate(p.start_date)],
    ["Target date", p.is_delayed ? `${formatDate(p.target_date)} (delayed)` : formatDate(p.target_date)],
    ["Team size", String(p.member_count)],
    ["My roles", p.my_roles.map(label).join(", ")],
    ["Last updated", formatDateTime(p.updated_at)],
  ];

  return (
    <div className="grid gap-6 lg:grid-cols-3">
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

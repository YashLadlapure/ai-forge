"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardHeader, EmptyState, ErrorState, HealthBadge, PageHeader, Spinner, StatusBadge, Button } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate, formatDateTime, label, methodologyLabel } from "@/lib/format";
import type { Dashboard } from "@/lib/types";

function Kpi({ title, value, href }: { title: string; value: number; href: string }) {
  return (
    <Link href={href} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm hover:border-indigo-300">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{title}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900">{value}</p>
    </Link>
  );
}

export default function DashboardPage() {
  const q = useQuery({ queryKey: ["dashboard"], queryFn: () => api<Dashboard>("/dashboard") });

  if (q.isLoading) return <Spinner />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!;

  const byStatus = ["planning", "active", "on_hold", "completed"].map((s) => ({
    status: label(s),
    projects: d.projects.filter((p) => p.status === s).length,
  }));

  return (
    <>
      <PageHeader
        title="Organization dashboard"
        description="Projects you are a member of."
        action={
          <Link href="/projects/new">
            <Button>New project</Button>
          </Link>
        }
      />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Kpi title="Total projects" value={d.counts.total} href="/projects" />
        <Kpi title="Active" value={d.counts.active} href="/projects?status=active" />
        <Kpi title="Completed" value={d.counts.completed} href="/projects?status=completed" />
        <Kpi title="Delayed" value={d.counts.delayed} href="/projects" />
        <Kpi title="At risk" value={d.counts.at_risk} href="/projects" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Project health" />
          {d.projects.length === 0 ? (
            <EmptyState
              title="No projects yet"
              description="Create your first project to start tracking objectives, scope and team."
              action={
                <Link href="/projects/new">
                  <Button>Create project</Button>
                </Link>
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-5 py-2 font-medium">Project</th>
                    <th className="px-3 py-2 font-medium">Methodology</th>
                    <th className="px-3 py-2 font-medium">Status</th>
                    <th className="px-3 py-2 font-medium">Health</th>
                    <th className="px-3 py-2 font-medium">Target</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {d.projects.map((p) => (
                    <tr key={p.id}>
                      <td className="px-5 py-2.5">
                        <Link href={`/projects/${p.id}`} className="font-medium text-indigo-700 hover:underline">
                          {p.name}
                        </Link>
                        <span className="ml-2 text-xs text-slate-500">{p.key}</span>
                      </td>
                      <td className="px-3 py-2.5">{methodologyLabel[p.methodology] ?? p.methodology}</td>
                      <td className="px-3 py-2.5">
                        <StatusBadge status={p.status} />
                      </td>
                      <td className="px-3 py-2.5">
                        <HealthBadge health={p.health} />
                      </td>
                      <td className={`px-3 py-2.5 ${p.is_delayed ? "font-medium text-red-700" : ""}`}>
                        {formatDate(p.target_date)}
                        {p.is_delayed && " (delayed)"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card>
          <CardHeader title="Projects by status" />
          <div className="h-56 px-2 py-4">
            {d.projects.length === 0 ? (
              <EmptyState title="No data yet" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={byStatus}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="status" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="projects" fill="#4f46e5" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader title="Recent activity" />
          {d.recent_activity.length === 0 ? (
            <EmptyState title="No activity yet" />
          ) : (
            <ul className="divide-y divide-slate-100">
              {d.recent_activity.map((a) => (
                <li key={a.id} className="flex items-start justify-between gap-4 px-5 py-3 text-sm">
                  <span>
                    {a.project_id ? (
                      <Link href={`/projects/${a.project_id}/activity`} className="hover:underline">
                        {a.summary}
                      </Link>
                    ) : (
                      a.summary
                    )}
                  </span>
                  <time className="shrink-0 text-xs text-slate-500">{formatDateTime(a.created_at)}</time>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <CardHeader title="Coming in later phases" />
          <ul className="space-y-2 px-5 py-4 text-sm text-slate-600">
            {d.unavailable.map((u) => (
              <li key={u.widget}>
                <span className="font-medium text-slate-800">{label(u.widget)}</span>
                <br />
                {u.reason}
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}

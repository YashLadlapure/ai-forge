"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { RunDialog } from "@/components/RunDialog";
import { RunStatusBadge } from "@/components/RunBadges";
import { Button, Card, CardHeader, EmptyState, ErrorState, Pagination, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime, label } from "@/lib/format";
import { useProjectId } from "@/lib/hooks";
import type { AgentInfo, AgentRun, Page } from "@/lib/types";

export default function AgentsPage() {
  const id = useProjectId();
  const [page, setPage] = useState(1);
  const [running, setRunning] = useState<AgentInfo | null>(null);
  const agents = useQuery({ queryKey: ["agents", id], queryFn: () => api<AgentInfo[]>(`/projects/${id}/agents`) });
  const runs = useQuery({
    queryKey: ["agent-runs", id, page],
    queryFn: () => api<Page<AgentRun>>(`/projects/${id}/agent-runs`, { query: { page, page_size: 15 } }),
    placeholderData: keepPreviousData,
    // Runs execute in the background: keep refreshing while any is still working.
    refetchInterval: (q) => (q.state.data?.items.some((r) => r.status === "queued" || r.status === "running") ? 2000 : false),
  });

  return (
    <div className="space-y-6">
      <p className="text-sm text-slate-600">Specialist agents draft requirements, plans and architecture. Each result is saved as a draft artifact and sent for human approval. Agents act with your permissions and never approve anything.</p>
      {agents.isLoading ? <Spinner /> : agents.isError ? <ErrorState error={agents.error} onRetry={() => agents.refetch()} /> : (
        <div className="grid gap-4 md:grid-cols-3">
          {agents.data!.map((a) => (
            <Card key={a.key} className="flex flex-col p-5">
              <h2 className="text-base font-semibold text-slate-900">{a.name}</h2>
              <p className="mt-1 flex-1 text-sm text-slate-600">{a.description}</p>
              <p className="mt-3 text-xs text-slate-500">Produces: {label(a.artifact_type)}</p>
              <p className="text-xs text-slate-500">Roles: {a.allowed_roles.map(label).join(", ")}</p>
              <div className="mt-4"><Button onClick={() => setRunning(a)} disabled={!a.can_run} title={a.can_run ? undefined : "Your project role cannot run this agent"}>Run agent</Button></div>
            </Card>
          ))}
        </div>
      )}
      <Card>
        <CardHeader title="Run history" />
        {runs.isLoading ? <Spinner /> : runs.isError ? <ErrorState error={runs.error} onRetry={() => runs.refetch()} /> : runs.data!.items.length === 0 ? (
          <EmptyState title="No runs yet" description="Start an agent to see its history here." />
        ) : (
          <ul className="divide-y divide-white/60">
            {runs.data!.items.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm">
                <div className="min-w-0">
                  <Link href={`/projects/${id}/agents/${r.id}`} className="font-medium text-slate-900 hover:underline">{r.agent_name}</Link>
                  <p className="max-w-xl truncate text-slate-600">{r.task}</p>
                  <p className="text-xs text-slate-500">{r.requested_by_name} · {formatDateTime(r.created_at)}{r.model && ` · ${r.provider}/${r.model}`}</p>
                </div>
                <RunStatusBadge status={r.status} />
              </li>
            ))}
          </ul>
        )}
        {runs.data && <Pagination page={runs.data.page} pageSize={runs.data.page_size} total={runs.data.total} onPage={setPage} />}
      </Card>
      {running && <RunDialog projectId={id} agent={running} onClose={() => setRunning(null)} />}
    </div>
  );
}

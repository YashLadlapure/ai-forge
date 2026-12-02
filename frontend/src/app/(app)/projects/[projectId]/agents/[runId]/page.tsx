"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { RunDialog } from "@/components/RunDialog";
import { RunStatusBadge } from "@/components/RunBadges";
import { Badge, Button, Card, CardHeader, ErrorState, FormError, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useProjectId } from "@/lib/hooks";
import type { AgentInfo, AgentRun } from "@/lib/types";

export default function RunPage() {
  const id = useProjectId();
  const { runId } = useParams<{ runId: string }>();
  const qc = useQueryClient();
  const [again, setAgain] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["agent-run", runId],
    queryFn: () => api<AgentRun>(`/projects/${id}/agent-runs/${runId}`),
    refetchInterval: (query) => (["queued", "running"].includes(query.state.data?.status ?? "") ? 1500 : false),
  });
  const agents = useQuery({ queryKey: ["agents", id], queryFn: () => api<AgentInfo[]>(`/projects/${id}/agents`) });
  const cancel = useMutation({
    mutationFn: () => api(`/projects/${id}/agent-runs/${runId}/cancel`, { method: "POST" }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["agent-run", runId] }); qc.invalidateQueries({ queryKey: ["agent-runs"] }); },
    onError: (e) => setError(e.message),
  });
  if (q.isLoading) return <Spinner />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const r = q.data!;
  const agent = agents.data?.find((a) => a.key === r.agent_key);
  const active = r.status === "queued" || r.status === "running";

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="space-y-6 lg:col-span-2">
        <Card className="p-5">
          <Link href={`/projects/${id}/agents`} className="text-sm text-slate-500 hover:underline">AI Agents</Link>
          <div className="mt-1 flex flex-wrap items-center gap-3">
            <h2 className="text-lg font-semibold text-slate-900">{r.agent_name}</h2>
            <RunStatusBadge status={r.status} />
          </div>
          <p className="mt-1 text-xs text-slate-500">Requested by {r.requested_by_name} · {formatDateTime(r.created_at)}</p>
          <FormError message={error} />
          {active && <p role="status" className="mt-3 text-sm text-slate-600">Working in the background. This page updates by itself.</p>}
          {r.error && <p role="alert" className="mt-3 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">{r.error}</p>}
          <div className="mt-4 flex flex-wrap gap-2">
            {r.result_artifact_id && <Link href={`/projects/${id}/artifacts/${r.result_artifact_id}`} className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700">Open the draft (v{r.result_version})</Link>}
            {active && <Button variant="secondary" onClick={() => cancel.mutate()} loading={cancel.isPending}>Cancel</Button>}
            {!active && agent?.can_run && <Button variant="secondary" onClick={() => setAgain(true)}>Run again</Button>}
          </div>
        </Card>
        <Card>
          <CardHeader title="Task" />
          <div className="space-y-3 p-5 text-sm">
            <p className="whitespace-pre-wrap">{r.task}</p>
            {r.feedback && <div><p className="text-xs uppercase text-slate-500">Feedback addressed</p><p className="whitespace-pre-wrap">{r.feedback}</p></div>}
          </div>
        </Card>
        {r.output && (
          <Card>
            <CardHeader title="Validated output" />
            <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words p-5 font-mono text-xs text-slate-800">{JSON.stringify(r.output, null, 2)}</pre>
          </Card>
        )}
      </div>
      <Card className="h-fit">
        <CardHeader title="Provenance" />
        <dl className="space-y-2 p-5 text-sm">
          <div><dt className="text-xs uppercase text-slate-500">Model</dt><dd>{r.model ? `${r.provider} / ${r.model}` : "—"}</dd></div>
          <div><dt className="text-xs uppercase text-slate-500">Prompt version</dt><dd>{r.prompt_version ?? "—"}</dd></div>
          <div><dt className="text-xs uppercase text-slate-500">Tokens (in / out)</dt><dd>{r.tokens_in ?? "—"} / {r.tokens_out ?? "—"}</dd></div>
          <div><dt className="text-xs uppercase text-slate-500">Model time</dt><dd>{r.latency_ms != null ? `${(r.latency_ms / 1000).toFixed(1)} s` : "—"}</dd></div>
          <div><dt className="text-xs uppercase text-slate-500">Cost</dt><dd className="text-slate-500">Not available</dd></div>
        </dl>
        {r.use_memory && (
          <div className="border-t border-white/60 p-5">
            <p className="mb-2 text-xs uppercase text-slate-500">Project memory used</p>
            {r.context_refs && r.context_refs.length > 0 ? (
              <ul className="space-y-1 text-xs">
                {r.context_refs.map((c, i) => (
                  <li key={i}><Link href={`/projects/${id}/artifacts/${c.artifact_id}`} className="text-indigo-700 hover:underline">{c.title} v{c.version}</Link>{c.heading && ` > ${c.heading}`}</li>
                ))}
              </ul>
            ) : <p className="text-xs text-slate-600">Nothing relevant was found.</p>}
          </div>
        )}
        {r.calls && r.calls.length > 0 && (
          <div className="border-t border-white/60 p-5">
            <p className="mb-2 text-xs uppercase text-slate-500">Model calls</p>
            <ul className="space-y-2 text-xs">
              {r.calls.map((c, i) => (
                <li key={i}>
                  <Badge color={c.status === "ok" ? "green" : c.status === "error" ? "red" : "amber"}>{c.status.replace("_", " ")}</Badge> {c.provider}/{c.model} · {c.latency_ms} ms
                  {c.error && <p className="mt-0.5 text-slate-600">{c.error}</p>}
                </li>
              ))}
            </ul>
          </div>
        )}
      </Card>
      {again && agent && <RunDialog projectId={id} agent={agent} preset={{ task: r.task, inputs: r.input_artifact_ids }} onClose={() => setAgain(false)} />}
    </div>
  );
}

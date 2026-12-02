"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { DeliveryHealth } from "@/components/AnalyticsParts";
import { Badge, Button, Card, CardHeader, ErrorState, Field, FormError, Input, Pagination, Select, Spinner, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime, label } from "@/lib/format";
import { useProject, useProjectId } from "@/lib/hooks";
import type { DeploymentSummary, DeploymentT, Page } from "@/lib/types";

const COLOR = { succeeded: "green", failed: "red", rolled_back: "amber" } as const;

export default function DeploymentsPage() {
  const id = useProjectId();
  const qc = useQueryClient();
  const { data: project } = useProject();
  const canRecord = !!project && project.my_roles.some((r) => r === "project_manager" || r === "devops_engineer");
  const [page, setPage] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const [f, setF] = useState({ environment: "production", version: "", status: "succeeded", git_ref: "", notes: "" });
  const summary = useQuery({ queryKey: ["deploy-summary", id], queryFn: () => api<DeploymentSummary>(`/projects/${id}/deployments/summary`) });
  const list = useQuery({ queryKey: ["deployments", id, page], queryFn: () => api<Page<DeploymentT>>(`/projects/${id}/deployments`, { query: { page, page_size: 15 } }) });
  const record = useMutation({
    mutationFn: () => api(`/projects/${id}/deployments`, { method: "POST", body: f }),
    onSuccess: () => { setError(null); setF({ ...f, version: "", git_ref: "", notes: "" }); setPage(1); qc.invalidateQueries({ queryKey: ["deployments", id] }); qc.invalidateQueries({ queryKey: ["deploy-summary", id] }); qc.invalidateQueries({ queryKey: ["analytics", id] }); },
    onError: (e) => setError(e.message),
  });
  if (summary.isLoading) return <Spinner />;
  if (summary.isError) return <ErrorState error={summary.error} onRetry={() => summary.refetch()} />;
  const s = summary.data!;
  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-3">
        {s.environments.map((e) => (
          <div key={e.environment} className="glass rounded-2xl p-4 text-sm">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label(e.environment)}</p>
            {e.last_status ? (
              <>
                <p className="mt-1 text-lg font-semibold">{e.last_version} <Badge color={COLOR[e.last_status as keyof typeof COLOR]}>{label(e.last_status)}</Badge></p>
                <p className="text-xs text-slate-600">{formatDateTime(e.last_deployed_at!)}{!e.healthy && e.last_good_version && ` · last good: ${e.last_good_version}`}</p>
              </>
            ) : <p className="mt-1 text-slate-600">Nothing recorded.</p>}
          </div>
        ))}
      </div>
      <DeliveryHealth d={s} />
      <Card>
        <CardHeader title="Deployments" />
        <div className="space-y-3 p-5 text-sm">
          <p className="text-xs text-slate-600">These are records entered by your team. AI-FORGE does not deploy anything or check live servers.</p>
          {list.isLoading ? <Spinner /> : list.data?.items.length === 0 ? <p className="text-slate-600">No deployments recorded.</p> : (
            <ul className="divide-y divide-white/60">
              {list.data?.items.map((d) => (
                <li key={d.id} className="py-2">
                  <Badge color={COLOR[d.status as keyof typeof COLOR]}>{label(d.status)}</Badge> <span className="font-medium">{d.version}</span> to {d.environment}
                  <span className="block text-xs text-slate-500">{formatDateTime(d.deployed_at)} · {d.created_by_name ?? "unknown"}{d.git_ref && ` · ${d.git_ref}`}{d.notes && ` — ${d.notes}`}</span>
                </li>
              ))}
            </ul>
          )}
          {list.data && <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />}
          {canRecord && (
            <form className="space-y-3 border-t border-white/60 pt-4" onSubmit={(e) => { e.preventDefault(); record.mutate(); }}>
              <p className="font-medium">Record a deployment</p>
              <FormError message={error} />
              <div className="grid gap-3 sm:grid-cols-4">
                <Field label="Environment" htmlFor="env"><Select id="env" value={f.environment} onChange={(e) => setF({ ...f, environment: e.target.value })}>{["development", "staging", "production"].map((x) => <option key={x} value={x}>{label(x)}</option>)}</Select></Field>
                <Field label="Version" htmlFor="ver"><Input id="ver" required maxLength={80} value={f.version} onChange={(e) => setF({ ...f, version: e.target.value })} /></Field>
                <Field label="Result" htmlFor="st"><Select id="st" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>{["succeeded", "failed", "rolled_back"].map((x) => <option key={x} value={x}>{label(x)}</option>)}</Select></Field>
                <Field label="Git ref (optional)" htmlFor="ref"><Input id="ref" maxLength={200} value={f.git_ref} onChange={(e) => setF({ ...f, git_ref: e.target.value })} /></Field>
              </div>
              <Field label="Notes (optional)" htmlFor="nt"><Textarea id="nt" rows={2} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
              <Button type="submit" loading={record.isPending}>Record</Button>
            </form>
          )}
        </div>
      </Card>
    </div>
  );
}

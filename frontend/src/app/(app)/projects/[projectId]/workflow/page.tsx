"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Circle, Loader2 } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, FormError, Modal, Spinner, Textarea, cx } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { formatDateTime, label } from "@/lib/format";
import { useProjectId, useWorkflow } from "@/lib/hooks";
import type { Stage, WorkflowEvent } from "@/lib/types";

const stageColor = { pending: "slate", active: "blue", completed: "green" } as const;

export default function WorkflowPage() {
  const id = useProjectId();
  const qc = useQueryClient();
  const wf = useWorkflow();
  const history = useQuery({ queryKey: ["workflow-history", id], queryFn: () => api<WorkflowEvent[]>(`/projects/${id}/workflow/history`) });
  const [pending, setPending] = useState<{ stage: Stage; action: "start" | "complete" | "reopen" } | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  const go = useMutation({
    mutationFn: () => api(`/projects/${id}/workflow/stages/${pending!.stage.id}/transition`, { method: "POST", body: { action: pending!.action, note } }),
    onSuccess: () => {
      setPending(null); setNote(""); setError(null);
      for (const k of ["workflow", "workflow-history", "overview", "activity"]) qc.invalidateQueries({ queryKey: [k] });
    },
    onError: (e) => {
      const unmet = e instanceof ApiError && e.code === "not_ready" && Array.isArray(e.details) ? (e.details as { label: string; detail: string }[]).map((d) => `${d.label}${d.detail ? ` (${d.detail})` : ""}`).join("; ") : null;
      setError(unmet ? `Not ready yet: ${unmet}` : e.message);
    },
  });

  if (wf.isLoading) return <Spinner />;
  if (wf.isError) return <ErrorState error={wf.error} onRetry={() => wf.refetch()} />;
  const w = wf.data!;
  const verb = { start: "Start", complete: "Complete", reopen: "Reopen" } as const;

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="space-y-4 lg:col-span-2">
        <p className="text-sm text-slate-600">
          {label(w.methodology)} phases. A phase can be completed once its exit criteria are met; the next phase then starts and its owners are notified.
        </p>
        {w.stages.map((s, idx) => (
          <Card key={s.id} className={cx("p-5", s.status === "active" && "ring-2 ring-indigo-300")}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-xs text-slate-500">Phase {idx + 1}</p>
                <h2 className="text-base font-semibold text-slate-900">{s.name} <Badge color={stageColor[s.status]}>{label(s.status)}</Badge></h2>
                <p className="mt-1 text-xs text-slate-600">Owners: {s.owner_roles.map(label).join(", ")}</p>
              </div>
              {w.can_manage && (
                <div className="flex gap-2">
                  {s.status === "pending" && <Button variant="secondary" onClick={() => setPending({ stage: s, action: "start" })}>Start</Button>}
                  {s.status === "active" && <Button onClick={() => setPending({ stage: s, action: "complete" })} disabled={!s.ready} title={s.ready ? undefined : "Exit criteria are not met yet"}>Complete phase</Button>}
                  {s.status === "completed" && <Button variant="ghost" onClick={() => setPending({ stage: s, action: "reopen" })}>Reopen</Button>}
                </div>
              )}
            </div>
            {s.readiness.length > 0 && (
              <ul className="mt-3 space-y-1.5 text-sm" aria-label={`Readiness for ${s.name}`}>
                {s.readiness.map((r) => (
                  <li key={r.label} className="flex items-center gap-2">
                    {r.met ? <Check className="size-4 text-emerald-600" aria-label="Met" /> : <Circle className="size-4 text-slate-400" aria-label="Not met" />}
                    <span className={r.met ? "text-slate-700" : "text-slate-900"}>{r.label}</span>
                    {!r.met && r.detail && <span className="text-xs text-slate-500">— {r.detail}</span>}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        ))}
      </div>
      <Card className="h-fit">
        <CardHeader title="History" />
        {history.isLoading ? <Spinner /> : history.data?.length === 0 ? <EmptyState title="No transitions yet" /> : (
          <ul className="divide-y divide-white/60 text-sm">
            {history.data?.map((e) => (
              <li key={e.id} className="px-5 py-3">
                <p><span className="font-medium">{e.stage_name}</span>: {label(e.from_status)} → {label(e.to_status)}</p>
                {e.note && <p className="text-slate-600">{e.note}</p>}
                <p className="text-xs text-slate-500">{e.actor_name} · {formatDateTime(e.created_at)}</p>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Modal open={!!pending} title={pending ? `${verb[pending.action]} ${pending.stage.name}` : ""} onClose={() => { setPending(null); setError(null); }}>
        <FormError message={error} />
        <label htmlFor="note" className="mb-1 mt-2 block text-sm font-medium text-slate-800">Note (optional)</label>
        <Textarea id="note" rows={3} value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} />
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => { setPending(null); setError(null); }}>Cancel</Button>
          <Button onClick={() => go.mutate()} loading={go.isPending}>{pending && verb[pending.action]}</Button>
        </div>
      </Modal>
      {go.isPending && <Loader2 className="sr-only" aria-hidden />}
    </div>
  );
}

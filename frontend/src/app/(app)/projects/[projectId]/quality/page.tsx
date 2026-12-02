"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Badge, Button, Card, CardHeader, ErrorState, Field, FormError, Input, Modal, Pagination, Select, Spinner, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime, label } from "@/lib/format";
import { useProject, useProjectId } from "@/lib/hooks";
import type { AgentRun, ExecutionT, Page, QualitySummary, TestCaseT, WorkItem } from "@/lib/types";

const RESULT_COLOR = { pass: "green", fail: "red", blocked: "amber", skipped: "slate", "": "slate" } as const;
const KINDS = ["functional", "edge", "negative", "security", "performance", "accessibility"];

function Stat({ name, value, hint }: { name: string; value: string | number; hint?: string }) {
  return (
    <div className="glass rounded-2xl p-4">
      <p className="text-xs uppercase text-slate-500">{name}</p>
      <p className="text-2xl font-semibold text-slate-900">{value}</p>
      {hint && <p className="text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

function RunDialog({ id, tc, onClose }: { id: string; tc: TestCaseT; onClose: () => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState({ result: "pass", notes: "", build_ref: "", create_bug: false });
  const [error, setError] = useState<string | null>(null);
  const history = useQuery({ queryKey: ["executions", tc.id], queryFn: () => api<ExecutionT[]>(`/projects/${id}/test-cases/${tc.id}/executions`) });
  const run = useMutation({
    mutationFn: () => api(`/projects/${id}/test-cases/${tc.id}/executions`, { method: "POST", body: f }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["test-cases", id] }); qc.invalidateQueries({ queryKey: ["quality", id] }); qc.invalidateQueries({ queryKey: ["executions", tc.id] }); setError(null); setF({ ...f, notes: "", create_bug: false }); },
    onError: (e) => setError(e.message),
  });
  return (
    <Modal open title={tc.title} onClose={onClose} wide>
      <div className="space-y-4 text-sm">
        {tc.preconditions && <p><span className="font-medium">Before you start:</span> {tc.preconditions}</p>}
        {tc.steps.length > 0 && <ol className="list-decimal pl-5">{tc.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>}
        {tc.expected && <p><span className="font-medium">Expected:</span> {tc.expected}</p>}
        <form className="space-y-3 border-t border-white/60 pt-3" onSubmit={(e) => { e.preventDefault(); run.mutate(); }}>
          <FormError message={error} />
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Result" htmlFor="res"><Select id="res" value={f.result} onChange={(e) => setF({ ...f, result: e.target.value, create_bug: e.target.value === "fail" ? f.create_bug : false })}>{["pass", "fail", "blocked", "skipped"].map((r) => <option key={r} value={r}>{label(r)}</option>)}</Select></Field>
            <Field label="Build or version" htmlFor="build"><Input id="build" maxLength={120} value={f.build_ref} onChange={(e) => setF({ ...f, build_ref: e.target.value })} /></Field>
          </div>
          <Field label="Notes" htmlFor="notes"><Textarea id="notes" rows={2} maxLength={4000} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
          {f.result === "fail" && <label className="flex items-center gap-2"><input type="checkbox" checked={f.create_bug} onChange={(e) => setF({ ...f, create_bug: e.target.checked })} /> Create a bug for this failure</label>}
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Close</Button><Button type="submit" loading={run.isPending}>Record result</Button></div>
        </form>
        <div>
          <p className="mb-1 text-xs uppercase text-slate-500">History</p>
          {history.isLoading ? <Spinner /> : history.data?.length === 0 ? <p className="text-slate-600">Not run yet.</p> : (
            <ul className="space-y-1">{history.data?.map((h) => <li key={h.id}><Badge color={RESULT_COLOR[h.result as keyof typeof RESULT_COLOR]}>{h.result}</Badge> {formatDateTime(h.created_at)} · {h.executed_by_name ?? "unknown"}{h.build_ref && ` · ${h.build_ref}`}{h.notes && ` — ${h.notes}`}{h.bug_id && <> · <Link className="text-indigo-700 hover:underline" href={`/projects/${id}/items/${h.bug_id}`}>bug</Link></>}</li>)}</ul>
          )}
        </div>
      </div>
    </Modal>
  );
}

function NewCase({ id, onClose }: { id: string; onClose: () => void }) {
  const qc = useQueryClient();
  const reqs = useQuery({ queryKey: ["reqs", id], queryFn: () => api<Page<WorkItem>>(`/projects/${id}/work-items`, { query: { type: "requirement", page_size: 100 } }) });
  const [f, setF] = useState({ title: "", kind: "functional", requirement_id: "", steps: "", expected: "" });
  const [error, setError] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: () => api(`/projects/${id}/test-cases`, { method: "POST", body: { title: f.title, kind: f.kind, requirement_id: f.requirement_id || undefined, steps: f.steps.split("\n").filter((s) => s.trim()), expected: f.expected } }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["test-cases", id] }); qc.invalidateQueries({ queryKey: ["quality", id] }); onClose(); },
    onError: (e) => setError(e.message),
  });
  return (
    <Modal open title="New test case" onClose={onClose} wide>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); setError(null); create.mutate(); }}>
        <FormError message={error} />
        <Field label="Title" htmlFor="tt"><Input id="tt" required minLength={2} maxLength={200} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} autoFocus /></Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Kind" htmlFor="tk"><Select id="tk" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>{KINDS.map((k) => <option key={k} value={k}>{label(k)}</option>)}</Select></Field>
          <Field label="Requirement covered" htmlFor="tr"><Select id="tr" value={f.requirement_id} onChange={(e) => setF({ ...f, requirement_id: e.target.value })}><option value="">None</option>{reqs.data?.items.map((r) => <option key={r.id} value={r.id}>{r.key} {r.title}</option>)}</Select></Field>
        </div>
        <Field label="Steps (one per line)" htmlFor="ts"><Textarea id="ts" rows={4} value={f.steps} onChange={(e) => setF({ ...f, steps: e.target.value })} /></Field>
        <Field label="Expected result" htmlFor="te"><Textarea id="te" rows={2} value={f.expected} onChange={(e) => setF({ ...f, expected: e.target.value })} /></Field>
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={create.isPending}>Create</Button></div>
      </form>
    </Modal>
  );
}

export default function QualityPage() {
  const id = useProjectId();
  const qc = useQueryClient();
  const { data: project } = useProject();
  const canEdit = !!project && project.my_roles.some((r) => r !== "viewer");
  const [page, setPage] = useState(1);
  const [result, setResult] = useState("");
  const [open, setOpen] = useState<TestCaseT | null>(null);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const summary = useQuery({ queryKey: ["quality", id], queryFn: () => api<QualitySummary>(`/projects/${id}/quality/summary`) });
  const cases = useQuery({ queryKey: ["test-cases", id, page, result], queryFn: () => api<Page<TestCaseT>>(`/projects/${id}/test-cases`, { query: { status: "active", result: result || undefined, page, page_size: 15 } }) });
  const runs = useQuery({ queryKey: ["testing-runs", id], enabled: canEdit, queryFn: () => api<Page<AgentRun>>(`/projects/${id}/agent-runs`, { query: { agent_key: "testing", status: "succeeded", page_size: 20 } }) });
  const [runId, setRunId] = useState("");
  const importCases = useMutation({
    mutationFn: () => api<TestCaseT[]>(`/projects/${id}/test-cases/import`, { method: "POST", body: { run_id: runId } }),
    onSuccess: () => { setError(null); qc.invalidateQueries({ queryKey: ["test-cases", id] }); qc.invalidateQueries({ queryKey: ["quality", id] }); },
    onError: (e) => setError(e.message),
  });
  if (summary.isLoading) return <Spinner />;
  if (summary.isError) return <ErrorState error={summary.error} onRetry={() => summary.refetch()} />;
  const s = summary.data!;
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat name="Requirements covered" value={`${s.covered_requirements} / ${s.requirements}`} hint="with at least one active test case" />
        <Stat name="Pass rate" value={s.pass_rate != null ? `${Math.round(s.pass_rate * 100)}%` : "—"} hint={`${s.by_result.not_run} not run yet`} />
        <Stat name="Open bugs" value={s.open_bugs} hint={s.failing_ci_links ? `${s.failing_ci_links} open pull request(s) failing checks` : undefined} />
        {s.security && <Stat name="Open security findings" value={s.security.open_total} hint={Object.entries(s.security.open_by_severity).map(([k, v]) => `${v} ${k}`).join(", ") || undefined} />}
      </div>
      {s.uncovered.length > 0 && (
        <Card>
          <CardHeader title="Requirements without a test case" />
          <ul className="divide-y divide-white/60 text-sm">{s.uncovered.map((u) => <li key={u.id} className="px-5 py-2"><Link href={`/projects/${id}/items/${u.id}`} className="hover:underline"><span className="text-slate-500">{u.key}</span> {u.title}</Link></li>)}</ul>
        </Card>
      )}
      <Card>
        <CardHeader title="Test cases" action={canEdit ? <Button onClick={() => setCreating(true)}>New test case</Button> : undefined} />
        <div className="space-y-3 p-5 text-sm">
          <FormError message={error} />
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Last result" htmlFor="rf"><Select id="rf" value={result} onChange={(e) => { setResult(e.target.value); setPage(1); }}><option value="">Any</option>{["pass", "fail", "blocked", "skipped", "not_run"].map((r) => <option key={r} value={r}>{label(r)}</option>)}</Select></Field>
            {canEdit && runs.data && runs.data.items.length > 0 && (
              <>
                <Field label="Import from a Testing agent run" htmlFor="imp"><Select id="imp" value={runId} onChange={(e) => setRunId(e.target.value)}><option value="">Choose a run…</option>{runs.data.items.map((r) => <option key={r.id} value={r.id}>{formatDateTime(r.created_at)} — {r.task.slice(0, 50)}</option>)}</Select></Field>
                <Button variant="secondary" disabled={!runId} loading={importCases.isPending} onClick={() => importCases.mutate()}>Import</Button>
              </>
            )}
          </div>
          {cases.isLoading ? <Spinner /> : cases.data?.items.length === 0 ? <p className="text-slate-600">No test cases yet.</p> : (
            <ul className="divide-y divide-white/60">
              {cases.data?.items.map((t) => (
                <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <span>{t.title} <span className="text-xs text-slate-500">{label(t.kind)}{t.requirement_key && ` · ${t.requirement_key}`}{t.source !== "manual" && " · from agent"}</span></span>
                  <span className="flex items-center gap-2"><Badge color={RESULT_COLOR[t.latest_result as keyof typeof RESULT_COLOR]}>{t.latest_result || "not run"}</Badge>{canEdit ? <Button variant="ghost" onClick={() => setOpen(t)}>Run</Button> : <Button variant="ghost" onClick={() => setOpen(t)}>View</Button>}</span>
                </li>
              ))}
            </ul>
          )}
          {cases.data && <Pagination page={cases.data.page} pageSize={cases.data.page_size} total={cases.data.total} onPage={setPage} />}
        </div>
      </Card>
      {open && <RunDialog id={id} tc={open} onClose={() => setOpen(null)} />}
      {creating && <NewCase id={id} onClose={() => setCreating(false)} />}
    </div>
  );
}

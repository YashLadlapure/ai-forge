"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, CardHeader, ErrorState, Field, FormError, Input, Pagination, Select, Spinner, Textarea } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatDateTime, label } from "@/lib/format";
import { useProjectId } from "@/lib/hooks";
import type { FindingT, Page, ScanResultT } from "@/lib/types";

const SEV = { critical: "red", high: "red", medium: "amber", low: "blue", info: "slate" } as const;
const STATUSES = ["open", "triaged", "fixed", "accepted_risk", "false_positive"];

export default function SecurityPage() {
  const id = useProjectId();
  const qc = useQueryClient();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("open");
  const [severity, setSeverity] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dep, setDep] = useState({ filename: "requirements.txt", content: "" });
  const findings = useQuery({
    queryKey: ["findings", id, page, status, severity],
    queryFn: () => api<Page<FindingT>>(`/projects/${id}/security/findings`, { query: { status: status || undefined, severity: severity || undefined, page, page_size: 15 } }),
    retry: false,
  });
  const done = (r: ScanResultT) => { setError(null); setMsg(`Scanned ${r.scanned}: ${r.new} new, ${r.reopened} reopened, ${r.existing} already known${r.skipped ? `, ${r.skipped} entries skipped` : ""}. ${r.note}`); qc.invalidateQueries({ queryKey: ["findings", id] }); qc.invalidateQueries({ queryKey: ["quality", id] }); };
  const fail = (e: Error) => { setMsg(null); setError(e.message); };
  const secrets = useMutation({ mutationFn: () => api<ScanResultT>(`/projects/${id}/security/scans/secrets`, { method: "POST" }), onSuccess: done, onError: fail });
  const deps = useMutation({ mutationFn: () => api<ScanResultT>(`/projects/${id}/security/scans/dependencies`, { method: "POST", body: dep }), onSuccess: done, onError: fail });
  const triage = useMutation({
    mutationFn: (v: { fid: string; status: string; note: string }) => api(`/projects/${id}/security/findings/${v.fid}`, { method: "PATCH", body: { status: v.status, note: v.note } }),
    onSuccess: () => { setError(null); qc.invalidateQueries({ queryKey: ["findings", id] }); qc.invalidateQueries({ queryKey: ["quality", id] }); },
    onError: fail,
  });
  if (findings.isError && findings.error instanceof ApiError && findings.error.status === 403) {
    return <Card className="p-5 text-sm text-slate-700">Security findings are visible to project managers, security engineers and DevOps engineers.</Card>;
  }
  const change = (f: FindingT, next: string) => {
    let note = "";
    if (next === "accepted_risk" || next === "false_positive") {
      note = window.prompt("Why? (required)") ?? "";
      if (!note.trim()) return;
    }
    triage.mutate({ fid: f.id, status: next, note });
  };
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader title="Scans" />
        <div className="space-y-4 p-5 text-sm">
          <FormError message={error} />
          {msg && <p role="status" className="rounded-md bg-emerald-50 px-3 py-2 text-emerald-800">{msg}</p>}
          <div className="flex flex-wrap items-center gap-3">
            <Button onClick={() => secrets.mutate()} loading={secrets.isPending}>Scan artifacts and work items for secrets</Button>
            <span className="text-xs text-slate-600">Reads only what you can view. Findings show a short prefix, never the secret.</span>
          </div>
          <form className="space-y-2 border-t border-white/60 pt-4" onSubmit={(e) => { e.preventDefault(); deps.mutate(); }}>
            <p className="font-medium">Check dependencies for known advisories</p>
            <p className="text-xs text-slate-600">Paste a requirements.txt (pinned with ==) or a package.json. Package names and versions are sent to osv.dev.</p>
            <div className="flex gap-3"><Field label="File name" htmlFor="dfn"><Input id="dfn" value={dep.filename} onChange={(e) => setDep({ ...dep, filename: e.target.value })} className="w-48" /></Field></div>
            <Textarea aria-label="File contents" rows={5} value={dep.content} onChange={(e) => setDep({ ...dep, content: e.target.value })} className="font-mono text-xs" />
            <Button type="submit" variant="secondary" loading={deps.isPending} disabled={!dep.content.trim()}>Check dependencies</Button>
          </form>
        </div>
      </Card>
      <Card>
        <CardHeader title="Findings" />
        <div className="space-y-3 p-5 text-sm">
          <div className="flex flex-wrap gap-3">
            <Field label="Status" htmlFor="fs"><Select id="fs" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">Any</option>{STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</Select></Field>
            <Field label="Severity" htmlFor="fv"><Select id="fv" value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(1); }}><option value="">Any</option>{Object.keys(SEV).map((s) => <option key={s} value={s}>{label(s)}</option>)}</Select></Field>
          </div>
          {findings.isLoading ? <Spinner /> : findings.isError ? <ErrorState error={findings.error} onRetry={() => findings.refetch()} /> : findings.data!.items.length === 0 ? <p className="text-slate-600">No findings match.</p> : (
            <ul className="divide-y divide-white/60">
              {findings.data!.items.map((f) => (
                <li key={f.id} className="space-y-1 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium"><Badge color={SEV[f.severity as keyof typeof SEV]}>{f.severity}</Badge> {f.title}</span>
                    <Select aria-label={`Status of ${f.title}`} value={f.status} onChange={(e) => change(f, e.target.value)} className="w-40">{STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</Select>
                  </div>
                  <p className="text-slate-700">{f.detail}</p>
                  <p className="text-xs text-slate-500">{f.location} · {label(f.source)} · found {formatDateTime(f.created_at)}{f.status_note && ` · note: ${f.status_note}`}</p>
                </li>
              ))}
            </ul>
          )}
          {findings.data && <Pagination page={findings.data.page} pageSize={findings.data.page_size} total={findings.data.total} onPage={setPage} />}
        </div>
      </Card>
    </div>
  );
}

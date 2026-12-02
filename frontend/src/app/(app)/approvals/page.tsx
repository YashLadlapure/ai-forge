"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Badge, Button, Card, EmptyState, ErrorState, FormError, Modal, PageHeader, Pagination, Select, Spinner, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime, label } from "@/lib/format";
import type { Approval, Page } from "@/lib/types";

const color = { pending: "amber", approved: "green", rejected: "red", revision_requested: "blue" } as const;
type Decision = "approve" | "reject" | "request-revision";
const needsComment: Decision[] = ["reject", "request-revision"];

export default function ApprovalsPage() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("pending");
  const [page, setPage] = useState(1);
  const [acting, setActing] = useState<{ a: Approval; decision: Decision } | null>(null);
  const [comments, setComments] = useState("");
  const [error, setError] = useState<string | null>(null);

  const q = useQuery({
    queryKey: ["approvals", status, page],
    queryFn: () => api<Page<Approval>>("/approvals", { query: { status: status || undefined, page, page_size: 20 } }),
    placeholderData: keepPreviousData,
  });
  const decide = useMutation({
    mutationFn: () => api(`/approvals/${acting!.a.id}/${acting!.decision}`, { method: "POST", body: { comments } }),
    onSuccess: () => {
      setActing(null); setComments(""); setError(null);
      for (const k of ["approvals", "artifact", "artifacts", "workflow", "overview", "dashboard", "notifications"]) qc.invalidateQueries({ queryKey: [k] });
    },
    onError: (e) => setError(e.message),
  });
  const close = () => { setActing(null); setComments(""); setError(null); };
  const verb = { approve: "Approve", reject: "Reject", "request-revision": "Request changes" } as const;

  return (
    <>
      <PageHeader title="Approvals" description="Review artifact versions submitted for approval." />
      <Card>
        <div className="border-b border-white/60 p-4">
          <Select aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} className="w-56">
            <option value="">All</option>{["pending", "approved", "rejected", "revision_requested"].map((s) => <option key={s} value={s}>{label(s)}</option>)}
          </Select>
        </div>
        {q.isLoading ? <Spinner /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : q.data!.items.length === 0 ? (
          <EmptyState title="Nothing here" description="Submitted artifacts appear here for review." />
        ) : (
          <ul className="divide-y divide-white/60">
            {q.data!.items.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 text-sm">
                <div>
                  <p><Link className="font-medium hover:underline" href={`/projects/${a.project_id}/artifacts/${a.artifact_id}`}>{a.artifact_title}</Link> <span className="text-slate-500">v{a.version_number} · {label(a.artifact_type)} · {a.project_key}</span></p>
                  <p className="text-xs text-slate-500">Requested by {a.requested_by_name} · {formatDateTime(a.created_at)}{a.decided_by_name && ` · decided by ${a.decided_by_name}`}</p>
                  {a.comments && <p className="mt-1 text-slate-700">{a.comments}</p>}
                </div>
                <div className="flex items-center gap-2">
                  <Badge color={color[a.status]}>{label(a.status)}</Badge>
                  {a.status === "pending" && a.is_current && (
                    <>
                      <Button onClick={() => setActing({ a, decision: "approve" })}>Approve</Button>
                      <Button variant="secondary" onClick={() => setActing({ a, decision: "request-revision" })}>Request changes</Button>
                      <Button variant="ghost" onClick={() => setActing({ a, decision: "reject" })}>Reject</Button>
                    </>
                  )}
                  {a.status === "pending" && !a.is_current && <span className="text-xs text-slate-500">Superseded by a newer version</span>}
                </div>
              </li>
            ))}
          </ul>
        )}
        {q.data && <Pagination page={q.data.page} pageSize={q.data.page_size} total={q.data.total} onPage={setPage} />}
      </Card>
      <Modal open={!!acting} title={acting ? `${verb[acting.decision]}: ${acting.a.artifact_title}` : ""} onClose={close}>
        <form onSubmit={(e) => { e.preventDefault(); setError(null); decide.mutate(); }}>
          <FormError message={error} />
          <label htmlFor="comments" className="mb-1 mt-2 block text-sm font-medium text-slate-800">Comments{acting && needsComment.includes(acting.decision) ? " (required)" : " (optional)"}</label>
          <Textarea id="comments" rows={4} value={comments} onChange={(e) => setComments(e.target.value)} maxLength={2000} required={!!acting && needsComment.includes(acting.decision)} autoFocus />
          <div className="mt-4 flex justify-end gap-2"><Button type="button" variant="secondary" onClick={close}>Cancel</Button><Button type="submit" loading={decide.isPending}>{acting && verb[acting.decision]}</Button></div>
        </form>
      </Modal>
    </>
  );
}

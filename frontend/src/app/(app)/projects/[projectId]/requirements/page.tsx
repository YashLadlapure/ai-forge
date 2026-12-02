"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { PriorityBadge } from "@/components/ItemBadges";
import { WorkItemDialog } from "@/components/WorkItemDialog";
import { Badge, Button, Card, EmptyState, ErrorState, FormError, Input, Pagination, Select, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { label } from "@/lib/format";
import { useProject, useProjectId } from "@/lib/hooks";
import { REQUIREMENT_KINDS, REQUIREMENT_STATUSES, type Page, type WorkItem } from "@/lib/types";

export default function RequirementsPage() {
  const id = useProjectId();
  const qc = useQueryClient();
  const { data: project } = useProject();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [kind, setKind] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["work-items", id, "req", q, status, page],
    queryFn: () => api<Page<WorkItem>>(`/projects/${id}/work-items`, { query: { type: "requirement", q, status, page, page_size: 25, sort: "number" } }),
    placeholderData: keepPreviousData,
  });
  const setStatusOf = useMutation({
    mutationFn: (v: { item: WorkItem; status: string }) =>
      api(`/projects/${id}/work-items/${v.item.id}`, { method: "PATCH", body: { row_version: v.item.row_version, status: v.status } }),
    onSuccess: () => { setError(null); qc.invalidateQueries({ queryKey: ["work-items"] }); },
    onError: (e) => { setError(e.message); qc.invalidateQueries({ queryKey: ["work-items"] }); },
  });
  const canEdit = !!project && project.my_roles.some((r) => r !== "viewer");
  const rows = (list.data?.items ?? []).filter((r) => !kind || r.requirement_kind === kind);

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">Business, functional and non-functional requirements. Link work to a requirement from the work item page.</p>
        {canEdit && <Button onClick={() => setCreating(true)}>New requirement</Button>}
      </div>
      <Card>
        <div className="grid gap-3 border-b border-white/60 p-4 sm:grid-cols-3">
          <Input aria-label="Search" placeholder="Search requirements" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
          <Select aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="">All statuses</option>
            {REQUIREMENT_STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
          </Select>
          <Select aria-label="Kind" value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">All kinds</option>
            {REQUIREMENT_KINDS.map((k) => <option key={k} value={k}>{label(k)}</option>)}
          </Select>
        </div>
        <div className="px-4 pt-3"><FormError message={error} /></div>
        {list.isLoading ? <Spinner /> : list.isError ? <ErrorState error={list.error} onRetry={() => list.refetch()} /> : rows.length === 0 ? (
          <EmptyState title="No requirements" description={canEdit ? "Capture what the product must do, with acceptance criteria." : undefined} />
        ) : (
          <ul className="divide-y divide-white/60">
            {rows.map((r) => (
              <li key={r.id} className="flex flex-wrap items-start justify-between gap-3 px-5 py-3 text-sm">
                <div className="min-w-0 flex-1">
                  <p className="text-xs text-slate-500">{r.key}</p>
                  <Link href={`/projects/${id}/items/${r.id}`} className="font-medium text-slate-900 hover:underline">{r.title}</Link>
                  {r.acceptance_criteria && <p className="mt-1 line-clamp-2 text-slate-600">{r.acceptance_criteria}</p>}
                  <div className="mt-2 flex gap-1.5"><Badge color="indigo">{label(r.requirement_kind ?? "")}</Badge><PriorityBadge priority={r.priority} /></div>
                </div>
                {canEdit ? (
                  <Select aria-label={`Status of ${r.key}`} value={r.status} onChange={(e) => setStatusOf.mutate({ item: r, status: e.target.value })} className="w-40">
                    {REQUIREMENT_STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
                  </Select>
                ) : <Badge>{label(r.status)}</Badge>}
              </li>
            ))}
          </ul>
        )}
        {list.data && <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />}
      </Card>
      <WorkItemDialog open={creating} onClose={() => setCreating(false)} types={["requirement"]} defaultType="requirement" />
    </>
  );
}

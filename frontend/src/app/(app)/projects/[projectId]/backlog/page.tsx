"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Ban } from "lucide-react";
import { PriorityBadge, StateBadge, TypeBadge } from "@/components/ItemBadges";
import { WorkItemDialog } from "@/components/WorkItemDialog";
import { Button, Card, EmptyState, ErrorState, FormError, Input, Pagination, Select, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { label } from "@/lib/format";
import { useProject, useProjectId, useProjectMembers, useWorkflow } from "@/lib/hooks";
import { ITEM_TYPES, type Page, type Sprint, type WorkItem } from "@/lib/types";

export default function BacklogPage() {
  const id = useProjectId();
  const qc = useQueryClient();
  const { data: project } = useProject();
  const workflow = useWorkflow();
  const members = useProjectMembers();
  const [filters, setFilters] = useState({ q: "", type: "", status: "", assignee_id: "", backlog: true });
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const set = (patch: Partial<typeof filters>) => {
    setFilters((f) => ({ ...f, ...patch }));
    setPage(1);
  };
  const items = useQuery({
    queryKey: ["work-items", id, filters, page],
    queryFn: () => api<Page<WorkItem>>(`/projects/${id}/work-items`, { query: { ...filters, backlog: filters.backlog || undefined, page, page_size: 25 } }),
    placeholderData: keepPreviousData,
  });
  const sprints = useQuery({
    queryKey: ["sprints", id],
    queryFn: () => api<Sprint[]>(`/projects/${id}/sprints`),
    enabled: !!workflow.data?.uses_sprints,
  });
  const assign = useMutation({
    mutationFn: (v: { item: string; sprint: string }) =>
      api(`/projects/${id}/sprints/${v.sprint}/items`, { method: "POST", body: { item_ids: [v.item] } }),
    onSuccess: () => {
      setError(null);
      for (const k of ["work-items", "sprints", "board", "overview"]) qc.invalidateQueries({ queryKey: [k] });
    },
    onError: (e) => setError(e.message),
  });

  const canEdit = project?.capabilities && project.my_roles.some((r) => r !== "viewer");
  const canPlan = project?.capabilities.can_edit; // project managers manage sprints
  const open = (sprints.data ?? []).filter((s) => s.status !== "completed");

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">
          {filters.backlog ? "Unscheduled stories, tasks and bugs, in priority order." : "All work items in this project."}
        </p>
        {canEdit && <Button onClick={() => setCreating(true)}>Create item</Button>}
      </div>
      <Card>
        <div className="grid gap-3 border-b border-white/60 p-4 sm:grid-cols-2 lg:grid-cols-5">
          <Input aria-label="Search" placeholder="Search title or key" value={filters.q} onChange={(e) => set({ q: e.target.value })} />
          <Select aria-label="Type" value={filters.type} onChange={(e) => set({ type: e.target.value })}>
            <option value="">All types</option>
            {ITEM_TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}
          </Select>
          <Select aria-label="Status" value={filters.status} onChange={(e) => set({ status: e.target.value })}>
            <option value="">All statuses</option>
            {workflow.data?.columns.map((c) => <option key={c.key} value={c.key}>{c.name}</option>)}
          </Select>
          <Select aria-label="Assignee" value={filters.assignee_id} onChange={(e) => set({ assignee_id: e.target.value })}>
            <option value="">Anyone</option>
            {members.data?.map((m) => <option key={m.user_id} value={m.user_id}>{m.display_name}</option>)}
          </Select>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" checked={filters.backlog} onChange={(e) => set({ backlog: e.target.checked })} />
            Backlog only
          </label>
        </div>
        <div className="px-4 pt-3"><FormError message={error} /></div>
        {items.isLoading ? (
          <Spinner />
        ) : items.isError ? (
          <ErrorState error={items.error} onRetry={() => items.refetch()} />
        ) : items.data!.items.length === 0 ? (
          <EmptyState title="Nothing here yet" description={canEdit ? "Create the first work item to start planning." : "No items match."} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-white/60 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2">Key</th><th className="px-4 py-2">Title</th><th className="px-4 py-2">Type</th>
                  <th className="px-4 py-2">Status</th><th className="px-4 py-2">Priority</th><th className="px-4 py-2">Assignee</th>
                  <th className="px-4 py-2">Pts</th>{canPlan && workflow.data?.uses_sprints && <th className="px-4 py-2">Sprint</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-white/60">
                {items.data!.items.map((i) => (
                  <tr key={i.id}>
                    <td className="whitespace-nowrap px-4 py-2 text-slate-600">{i.key}</td>
                    <td className="px-4 py-2">
                      <Link href={`/projects/${id}/items/${i.id}`} className="font-medium text-slate-900 hover:underline">{i.title}</Link>
                      {i.blocked_by_open > 0 && (
                        <span title={`Blocked by ${i.blocked_by_open} open item(s)`} className="ml-2 inline-flex align-middle text-red-600">
                          <Ban className="size-4" aria-label="Blocked" />
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2"><TypeBadge type={i.type} /></td>
                    <td className="px-4 py-2"><StateBadge status={i.status} /></td>
                    <td className="px-4 py-2"><PriorityBadge priority={i.priority} /></td>
                    <td className="px-4 py-2 text-slate-700">{i.assignee_name ?? "—"}</td>
                    <td className="px-4 py-2">{i.story_points ?? "—"}</td>
                    {canPlan && workflow.data?.uses_sprints && (
                      <td className="px-4 py-2">
                        {["story", "task", "bug"].includes(i.type) && (
                          <Select
                            aria-label={`Sprint for ${i.key}`}
                            value={i.sprint_id ?? ""}
                            onChange={(e) => e.target.value && assign.mutate({ item: i.id, sprint: e.target.value })}
                            className="w-36"
                          >
                            <option value="">{i.sprint_id ? "—" : "Add to…"}</option>
                            {open.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                          </Select>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {items.data && <Pagination page={items.data.page} pageSize={items.data.page_size} total={items.data.total} onPage={setPage} />}
      </Card>
      <WorkItemDialog open={creating} onClose={() => setCreating(false)} />
    </>
  );
}

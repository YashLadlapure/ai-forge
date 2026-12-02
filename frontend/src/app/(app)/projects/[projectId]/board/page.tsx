"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { PriorityBadge, TypeBadge } from "@/components/ItemBadges";
import { Card, EmptyState, ErrorState, FormError, Select, Spinner, cx } from "@/components/ui";
import { api } from "@/lib/api";
import { useProject, useProjectId } from "@/lib/hooks";
import type { Board, Sprint, WorkItem } from "@/lib/types";

export default function BoardPage() {
  const id = useProjectId();
  const qc = useQueryClient();
  const { data: project } = useProject();
  const [sprintId, setSprintId] = useState("");
  const [dragging, setDragging] = useState<string | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const board = useQuery({
    queryKey: ["board", id, sprintId],
    queryFn: () => api<Board>(`/projects/${id}/board`, { query: { sprint_id: sprintId || undefined } }),
  });
  const sprints = useQuery({
    queryKey: ["sprints", id],
    queryFn: () => api<Sprint[]>(`/projects/${id}/sprints`),
    enabled: !!board.data?.uses_sprints,
  });
  const move = useMutation({
    mutationFn: (v: { item: string; status: string; before?: string }) =>
      api<WorkItem>(`/projects/${id}/work-items/${v.item}/move`, { method: "POST", body: { status: v.status, before_id: v.before } }),
    onMutate: async (v) => {
      // Show the card in its new column immediately; the refetch below confirms or reverts it.
      await qc.cancelQueries({ queryKey: ["board", id] });
      const prev = qc.getQueryData<Board>(["board", id, sprintId]);
      if (prev) {
        const card = prev.columns.flatMap((c) => c.items).find((i) => i.id === v.item);
        if (card)
          qc.setQueryData<Board>(["board", id, sprintId], {
            ...prev,
            columns: prev.columns.map((c) => {
              const rest = c.items.filter((i) => i.id !== v.item);
              if (c.key !== v.status) return { ...c, items: rest };
              const idx = v.before ? rest.findIndex((i) => i.id === v.before) : -1;
              const next = [...rest];
              next.splice(idx < 0 ? next.length : idx, 0, { ...card, status: v.status });
              return { ...c, items: next };
            }),
          });
      }
      return { prev };
    },
    onError: (e, _v, ctx) => {
      setError(e.message);
      if (ctx?.prev) qc.setQueryData(["board", id, sprintId], ctx.prev);
    },
    onSettled: () => {
      for (const k of ["board", "work-items", "overview", "activity"]) qc.invalidateQueries({ queryKey: [k] });
    },
  });

  const canEdit = !!project && project.my_roles.some((r) => r !== "viewer");

  if (board.isLoading) return <Spinner />;
  if (board.isError) return <ErrorState error={board.error} onRetry={() => board.refetch()} />;
  const b = board.data!;
  const total = b.columns.reduce((n, c) => n + c.items.length, 0);

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">
          {b.uses_sprints ? (b.sprint_name ? `Showing ${b.sprint_name}.` : "No sprint is active.") : "All stories, tasks and bugs."}
          {canEdit && " Drag cards between columns, or use the menu on each card."}
        </p>
        {b.uses_sprints && (
          <Select aria-label="Sprint" value={sprintId || b.sprint_id || ""} onChange={(e) => setSprintId(e.target.value)} className="w-56">
            {!b.sprint_id && <option value="">No active sprint</option>}
            {sprints.data?.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.status})</option>)}
          </Select>
        )}
      </div>
      <FormError message={error} />
      {total === 0 && b.uses_sprints && !b.sprint_id ? (
        <Card><EmptyState title="No active sprint" description="Start a sprint from the Sprints tab to see its work here." /></Card>
      ) : (
        <div className="grid gap-4 overflow-x-auto pb-2" style={{ gridTemplateColumns: `repeat(${b.columns.length}, minmax(15rem, 1fr))` }}>
          {b.columns.map((col) => (
            <section
              key={col.key}
              aria-label={col.name}
              onDragOver={(e) => { if (dragging) { e.preventDefault(); setOver(col.key); } }}
              onDragLeave={() => setOver((o) => (o === col.key ? null : o))}
              onDrop={(e) => {
                e.preventDefault();
                setOver(null);
                if (dragging) move.mutate({ item: dragging, status: col.key });
                setDragging(null);
              }}
              className={cx("glass min-h-48 rounded-2xl p-3", over === col.key && "ring-2 ring-indigo-400")}
            >
              <h2 className="mb-3 flex items-center justify-between text-sm font-semibold text-slate-800">
                {col.name}
                <span className="rounded-full bg-white/70 px-2 text-xs text-slate-600">{col.items.length}</span>
              </h2>
              <ul className="space-y-2">
                {col.items.map((i) => (
                  <li
                    key={i.id}
                    draggable={canEdit}
                    onDragStart={() => setDragging(i.id)}
                    onDragEnd={() => setDragging(null)}
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={(e) => {
                      e.preventDefault();
                      e.stopPropagation();
                      setOver(null);
                      if (dragging && dragging !== i.id) move.mutate({ item: dragging, status: col.key, before: i.id });
                      setDragging(null);
                    }}
                    className={cx("rounded-xl bg-white/80 p-3 text-sm shadow-sm", canEdit && "cursor-grab", dragging === i.id && "opacity-50")}
                  >
                    <div className="mb-1 flex items-center justify-between gap-2 text-xs text-slate-500">
                      <span>{i.key}</span>
                      {i.blocked_by_open > 0 && <span className="text-red-600">Blocked</span>}
                    </div>
                    <Link href={`/projects/${id}/items/${i.id}`} className="font-medium text-slate-900 hover:underline">{i.title}</Link>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <TypeBadge type={i.type} />
                      <PriorityBadge priority={i.priority} />
                      {i.story_points != null && <span className="text-xs text-slate-600">{i.story_points} pts</span>}
                    </div>
                    <div className="mt-2 flex items-center justify-between gap-2 text-xs text-slate-600">
                      <span>{i.assignee_name ?? "Unassigned"}</span>
                      {canEdit && (
                        <select
                          aria-label={`Move ${i.key}`}
                          value={col.key}
                          onChange={(e) => move.mutate({ item: i.id, status: e.target.value })}
                          className="rounded-md border border-slate-300 bg-white/80 px-1 py-0.5 text-xs"
                        >
                          {b.columns.map((c) => <option key={c.key} value={c.key}>{c.name}</option>)}
                        </select>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </>
  );
}

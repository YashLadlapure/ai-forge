"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { PriorityBadge, TypeBadge } from "@/components/ItemBadges";
import { GitLinks } from "@/components/GitLinks";
import { Predictions } from "@/components/Predictions";
import { WorkItemDialog } from "@/components/WorkItemDialog";
import { Button, Card, CardHeader, ConfirmDialog, ErrorState, Field, FormError, Input, Select, Spinner, Textarea } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, label } from "@/lib/format";
import { useProject, useProjectId, useProjectMembers, useWorkflow } from "@/lib/hooks";
import { PRIORITIES, REQUIREMENT_STATUSES, type CommentT, type Link as ItemLink, type Milestone, type Page, type Sprint, type WorkItem } from "@/lib/types";

export default function ItemPage() {
  const id = useProjectId();
  const { itemId } = useParams<{ itemId: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const { user } = useAuth();
  const { data: project } = useProject();
  const members = useProjectMembers();
  const workflow = useWorkflow();
  const item = useQuery({ queryKey: ["work-item", id, itemId], queryFn: () => api<WorkItem>(`/projects/${id}/work-items/${itemId}`) });
  const links = useQuery({ queryKey: ["links", id, itemId], queryFn: () => api<ItemLink[]>(`/projects/${id}/work-items/${itemId}/links`) });
  const comments = useQuery({ queryKey: ["comments", id, itemId], queryFn: () => api<CommentT[]>(`/projects/${id}/work-items/${itemId}/comments`) });
  const children = useQuery({
    queryKey: ["work-items", id, "children", itemId],
    queryFn: () => api<Page<WorkItem>>(`/projects/${id}/work-items`, { query: { parent_id: itemId, page_size: 100 } }),
  });
  const sprints = useQuery({ queryKey: ["sprints", id], queryFn: () => api<Sprint[]>(`/projects/${id}/sprints`), enabled: !!workflow.data?.uses_sprints });
  const milestones = useQuery({ queryKey: ["milestones", id], queryFn: () => api<Milestone[]>(`/projects/${id}/milestones`) });

  type Form = { title: string; description: string; acceptance_criteria: string; status: string; priority: string; assignee_id: string; story_points: string; sprint_id: string; milestone_id: string; due_date: string };
  const [edits, setF] = useState<Form | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [adding, setAdding] = useState(false);
  const [comment, setComment] = useState("");
  const [linkKey, setLinkKey] = useState("");
  const [linkKind, setLinkKind] = useState("blocks");

  const it = item.data;
  // The form shows the saved item until the user edits it.
  const f: Form = edits ?? {
    title: it?.title ?? "", description: it?.description ?? "", acceptance_criteria: it?.acceptance_criteria ?? "", status: it?.status ?? "", priority: it?.priority ?? "",
    assignee_id: it?.assignee_id ?? "", story_points: it?.story_points?.toString() ?? "", sprint_id: it?.sprint_id ?? "",
    milestone_id: it?.milestone_id ?? "", due_date: it?.due_date ?? "",
  };

  const refresh = () => {
    for (const k of ["work-item", "work-items", "board", "sprints", "overview", "links", "activity", "milestones"]) qc.invalidateQueries({ queryKey: [k] });
  };
  const save = useMutation({
    mutationFn: () => {
      const clear: string[] = [];
      const body: Record<string, unknown> = { row_version: it!.row_version, title: f.title, description: f.description, acceptance_criteria: f.acceptance_criteria, status: f.status, priority: f.priority };
      const opt = (name: string, value: string, num = false) => (value ? (body[name] = num ? Number(value) : value) : it![name as keyof WorkItem] != null && clear.push(name));
      opt("assignee_id", f.assignee_id); opt("story_points", f.story_points, true); opt("sprint_id", f.sprint_id); opt("milestone_id", f.milestone_id); opt("due_date", f.due_date);
      return api<WorkItem>(`/projects/${id}/work-items/${itemId}`, { method: "PATCH", body: { ...body, clear } });
    },
    onSuccess: (u) => { qc.setQueryData(["work-item", id, itemId], u); setF(null); setError(null); setSaved(true); refresh(); },
    onError: (e) => { setSaved(false); setError(e instanceof ApiError && e.code === "stale_version" ? "Someone else changed this item. Reload to see their changes, then re-apply yours." : e.message); },
  });
  const remove = useMutation({
    mutationFn: () => api(`/projects/${id}/work-items/${itemId}`, { method: "DELETE" }),
    onSuccess: () => { refresh(); router.replace(`/projects/${id}/backlog`); },
    onError: (e) => { setConfirmDelete(false); setError(e.message); },
  });
  const addComment = useMutation({
    mutationFn: () => api(`/projects/${id}/work-items/${itemId}/comments`, { method: "POST", body: { body: comment } }),
    onSuccess: () => { setComment(""); qc.invalidateQueries({ queryKey: ["comments"] }); },
    onError: (e) => setError(e.message),
  });
  const addLink = useMutation({
    mutationFn: async () => {
      const found = await api<Page<WorkItem>>(`/projects/${id}/work-items`, { query: { q: linkKey.trim(), page_size: 5 } });
      const target = found.items.find((x) => x.key.toLowerCase() === linkKey.trim().toLowerCase());
      if (!target) throw new Error(`No item with key ${linkKey.trim()} in this project`);
      return api(`/projects/${id}/work-items/${itemId}/links`, { method: "POST", body: { to_id: target.id, kind: linkKind } });
    },
    onSuccess: () => { setLinkKey(""); setError(null); refresh(); },
    onError: (e) => setError(e.message),
  });
  const removeLink = useMutation({
    mutationFn: (lid: string) => api(`/projects/${id}/work-items/${itemId}/links/${lid}`, { method: "DELETE" }),
    onSuccess: refresh,
    onError: (e) => setError(e.message),
  });

  if (item.isLoading || !project) return <Spinner />;
  if (item.isError) return <ErrorState error={item.error} onRetry={() => item.refetch()} />;
  const canEdit = project.my_roles.some((r) => r !== "viewer");
  const isReq = it!.type === "requirement";
  const statuses = isReq ? [...REQUIREMENT_STATUSES].map((s) => ({ key: s, name: label(s) })) : workflow.data?.columns ?? [];
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => { setSaved(false); setF({ ...f, [k]: e.target.value }); };

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="space-y-6 lg:col-span-2">
        <Card className="p-5">
          <div className="mb-3 flex flex-wrap items-center gap-2 text-sm text-slate-600">
            <Link href={`/projects/${id}/backlog`} className="hover:underline">Backlog</Link> / <span>{it!.key}</span>
            <TypeBadge type={it!.type} /><PriorityBadge priority={it!.priority} />
            {it!.parent_key && <span>in {it!.parent_key}</span>}
            {it!.blocked_by_open > 0 && <span className="text-red-600">Blocked by {it!.blocked_by_open} open item(s)</span>}
          </div>
          <FormError message={error} />
          {saved && <p role="status" className="mb-3 rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-800">Saved.</p>}
          <fieldset disabled={!canEdit} className="space-y-4">
            <Field label="Title" htmlFor="t"><Input id="t" value={f.title} onChange={set("title")} /></Field>
            <Field label="Description" htmlFor="d"><Textarea id="d" rows={5} value={f.description} onChange={set("description")} /></Field>
            {(isReq || it!.type === "story") && (
              <Field label="Acceptance criteria" htmlFor="ac"><Textarea id="ac" rows={4} value={f.acceptance_criteria} onChange={set("acceptance_criteria")} /></Field>
            )}
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="Status" htmlFor="s"><Select id="s" value={f.status} onChange={set("status")}>{statuses.map((c) => <option key={c.key} value={c.key}>{c.name}</option>)}</Select></Field>
              <Field label="Priority" htmlFor="p"><Select id="p" value={f.priority} onChange={set("priority")}>{PRIORITIES.map((p) => <option key={p} value={p}>{label(p)}</option>)}</Select></Field>
              {!isReq && <Field label="Assignee" htmlFor="a"><Select id="a" value={f.assignee_id} onChange={set("assignee_id")}><option value="">Unassigned</option>{members.data?.map((m) => <option key={m.user_id} value={m.user_id}>{m.display_name}</option>)}</Select></Field>}
              {["story", "task", "bug"].includes(it!.type) && <Field label="Story points" htmlFor="sp"><Input id="sp" type="number" min={0} value={f.story_points} onChange={set("story_points")} /></Field>}
              {workflow.data?.uses_sprints && ["story", "task", "bug"].includes(it!.type) && (
                <Field label="Sprint" htmlFor="sprint"><Select id="sprint" value={f.sprint_id} onChange={set("sprint_id")}><option value="">Backlog</option>{sprints.data?.filter((s) => s.status !== "completed" || s.id === it!.sprint_id).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
              )}
              <Field label="Milestone" htmlFor="m"><Select id="m" value={f.milestone_id} onChange={set("milestone_id")}><option value="">None</option>{milestones.data?.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</Select></Field>
              <Field label="Due date" htmlFor="due"><Input id="due" type="date" value={f.due_date} onChange={set("due_date")} /></Field>
            </div>
          </fieldset>
          {canEdit && (
            <div className="mt-4 flex justify-between border-t border-white/60 pt-4">
              <Button variant="danger" onClick={() => setConfirmDelete(true)}>Delete</Button>
              <Button onClick={() => save.mutate()} loading={save.isPending}>Save changes</Button>
            </div>
          )}
          <p className="mt-3 text-xs text-slate-500">Reported by {it!.reporter_name ?? "unknown"} · updated {formatDateTime(it!.updated_at)}</p>
        </Card>

        <Card>
          <CardHeader title={`Comments (${comments.data?.length ?? 0})`} />
          <div className="space-y-3 p-5">
            {comments.data?.map((c) => (
              <div key={c.id} className="text-sm">
                <p className="text-xs text-slate-500">{c.author_name}{c.author_id === user?.id && " (you)"} · {formatDateTime(c.created_at)}</p>
                <p className="whitespace-pre-wrap text-slate-800">{c.body}</p>
              </div>
            ))}
            <form onSubmit={(e) => { e.preventDefault(); if (comment.trim()) addComment.mutate(); }} className="flex gap-2">
              <Input aria-label="Add a comment" placeholder="Write a comment" value={comment} onChange={(e) => setComment(e.target.value)} maxLength={5000} />
              <Button type="submit" loading={addComment.isPending} disabled={!comment.trim()}>Post</Button>
            </form>
          </div>
        </Card>
      </div>

      <div className="space-y-6">
        {["story", "task", "bug", "subtask"].includes(it!.type) && <Predictions projectId={id} itemId={itemId} />}
        <GitLinks projectId={id} itemId={itemId} canEdit={canEdit} />
        <Card>
          <CardHeader title="Dependencies and links" />
          <div className="space-y-3 p-5 text-sm">
            {links.data?.length === 0 && <p className="text-slate-600">No links yet.</p>}
            <ul className="space-y-2">
              {links.data?.map((l) => (
                <li key={l.id} className="flex items-start justify-between gap-2">
                  <span>
                    <span className="text-slate-500">{l.direction === "outgoing" ? label(l.kind) : l.kind === "blocks" ? "Blocked by" : l.kind === "implements" ? "Implemented by" : "Related"}</span>{" "}
                    <Link href={`/projects/${id}/items/${l.other_id}`} className="font-medium hover:underline">{l.other_key}</Link> {l.other_title}
                    <span className="ml-1 text-xs text-slate-500">({label(l.other_status)})</span>
                  </span>
                  {canEdit && <button onClick={() => removeLink.mutate(l.id)} className="text-xs text-red-700 hover:underline" aria-label={`Remove link to ${l.other_key}`}>Remove</button>}
                </li>
              ))}
            </ul>
            {canEdit && (
              <form onSubmit={(e) => { e.preventDefault(); if (linkKey.trim()) addLink.mutate(); }} className="space-y-2 border-t border-white/60 pt-3">
                <Select aria-label="Link type" value={linkKind} onChange={(e) => setLinkKind(e.target.value)}>
                  <option value="blocks">This blocks…</option>
                  <option value="relates">Relates to…</option>
                  <option value="implements">Implements requirement…</option>
                </Select>
                <div className="flex gap-2">
                  <Input aria-label="Item key" placeholder={`${project.key}-12`} value={linkKey} onChange={(e) => setLinkKey(e.target.value)} />
                  <Button type="submit" variant="secondary" loading={addLink.isPending}>Link</Button>
                </div>
              </form>
            )}
          </div>
        </Card>

        {!isReq && !["subtask"].includes(it!.type) && (
          <Card>
            <CardHeader title="Child items" action={canEdit && <Button variant="ghost" onClick={() => setAdding(true)}>Add</Button>} />
            <ul className="divide-y divide-white/60 text-sm">
              {children.data?.items.length === 0 && <li className="px-5 py-3 text-slate-600">None yet.</li>}
              {children.data?.items.map((c) => (
                <li key={c.id} className="px-5 py-2"><Link href={`/projects/${id}/items/${c.id}`} className="hover:underline"><span className="text-slate-500">{c.key}</span> {c.title}</Link> <span className="text-xs text-slate-500">({label(c.status)})</span></li>
              ))}
            </ul>
          </Card>
        )}
      </div>
      <ConfirmDialog open={confirmDelete} title="Delete this item?" message="It disappears from the backlog and board. Items with children cannot be deleted." confirmLabel="Delete" loading={remove.isPending} onConfirm={() => remove.mutate()} onCancel={() => setConfirmDelete(false)} />
      <WorkItemDialog open={adding} onClose={() => setAdding(false)} types={it!.type === "epic" ? ["story", "task", "bug"] : it!.type === "story" ? ["task", "bug", "subtask"] : ["subtask"]} defaultType={it!.type === "epic" ? "story" : it!.type === "story" ? "task" : "subtask"} defaultParent={it!.id} />
    </div>
  );
}

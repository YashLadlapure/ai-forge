"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, FormError, Input, Modal, Select, Spinner, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate, label } from "@/lib/format";
import { useProject, useProjectId, useWorkflow } from "@/lib/hooks";
import type { Milestone, Sprint } from "@/lib/types";

const sprintColor = { planned: "blue", active: "green", completed: "slate" } as const;

export default function SprintsPage() {
  const id = useProjectId();
  const qc = useQueryClient();
  const { data: project } = useProject();
  const workflow = useWorkflow();
  const sprints = useQuery({ queryKey: ["sprints", id], queryFn: () => api<Sprint[]>(`/projects/${id}/sprints`) });
  const milestones = useQuery({ queryKey: ["milestones", id], queryFn: () => api<Milestone[]>(`/projects/${id}/milestones`) });
  const [error, setError] = useState<string | null>(null);
  const [newSprint, setNewSprint] = useState(false);
  const [newMilestone, setNewMilestone] = useState(false);
  const [completing, setCompleting] = useState<Sprint | null>(null);
  const [moveTo, setMoveTo] = useState("");
  const [form, setForm] = useState({ name: "", goal: "", start_date: "", end_date: "" });
  const [ms, setMs] = useState({ name: "", description: "", due_date: "" });

  const refresh = () => { for (const k of ["sprints", "board", "work-items", "overview", "milestones", "activity"]) qc.invalidateQueries({ queryKey: [k] }); };
  const onError = (e: Error) => setError(e.message);
  const createSprint = useMutation({
    mutationFn: () => api(`/projects/${id}/sprints`, { method: "POST", body: { name: form.name, goal: form.goal, start_date: form.start_date || undefined, end_date: form.end_date || undefined } }),
    onSuccess: () => { setNewSprint(false); setForm({ name: "", goal: "", start_date: "", end_date: "" }); setError(null); refresh(); },
    onError,
  });
  const start = useMutation({ mutationFn: (sid: string) => api(`/projects/${id}/sprints/${sid}/start`, { method: "POST" }), onSuccess: () => { setError(null); refresh(); }, onError });
  const complete = useMutation({
    mutationFn: (sid: string) => api(`/projects/${id}/sprints/${sid}/complete`, { method: "POST", body: { move_unfinished_to: moveTo || undefined } }),
    onSuccess: () => { setCompleting(null); setMoveTo(""); setError(null); refresh(); },
    onError: (e) => { setCompleting(null); setError(e.message); },
  });
  const createMs = useMutation({
    mutationFn: () => api(`/projects/${id}/milestones`, { method: "POST", body: ms }),
    onSuccess: () => { setNewMilestone(false); setMs({ name: "", description: "", due_date: "" }); setError(null); refresh(); },
    onError,
  });
  const setMsStatus = useMutation({
    mutationFn: (v: { id: string; status: string }) => api(`/projects/${id}/milestones/${v.id}`, { method: "PATCH", body: { status: v.status } }),
    onSuccess: refresh, onError,
  });
  const delMs = useMutation({ mutationFn: (mid: string) => api(`/projects/${id}/milestones/${mid}`, { method: "DELETE" }), onSuccess: refresh, onError });

  if (sprints.isLoading || !project || workflow.isLoading) return <Spinner />;
  if (sprints.isError) return <ErrorState error={sprints.error} onRetry={() => sprints.refetch()} />;
  const usesSprints = workflow.data?.uses_sprints;
  const canManage = project.capabilities.can_edit;

  return (
    <div className="space-y-6">
      <FormError message={error} />
      {usesSprints ? (
        <Card>
          <CardHeader title="Sprints" action={canManage && <Button variant="secondary" onClick={() => setNewSprint(true)}>New sprint</Button>} />
          {sprints.data!.length === 0 ? <EmptyState title="No sprints yet" description="Create a sprint, add backlog items to it from the Backlog tab, then start it." /> : (
            <ul className="divide-y divide-white/60">
              {sprints.data!.map((s) => (
                <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm">
                  <div>
                    <p className="font-medium text-slate-900">{s.name} <Badge color={sprintColor[s.status]}>{label(s.status)}</Badge></p>
                    {s.goal && <p className="text-slate-600">{s.goal}</p>}
                    <p className="text-xs text-slate-500">{formatDate(s.start_date)} – {formatDate(s.end_date)} · {s.done_count}/{s.item_count} items · {s.points_done}/{s.points_total} points</p>
                  </div>
                  {canManage && s.status === "planned" && <Button onClick={() => start.mutate(s.id)} loading={start.isPending && start.variables === s.id}>Start sprint</Button>}
                  {canManage && s.status === "active" && <Button variant="secondary" onClick={() => setCompleting(s)}>Complete sprint</Button>}
                </li>
              ))}
            </ul>
          )}
        </Card>
      ) : (
        <Card><EmptyState title="Sprints are not used here" description={`The ${label(project.methodology)} methodology plans work by phase. Use milestones and the Workflow tab instead.`} /></Card>
      )}

      <Card>
        <CardHeader title="Milestones" action={canManage && <Button variant="secondary" onClick={() => setNewMilestone(true)}>New milestone</Button>} />
        {milestones.data?.length === 0 ? <EmptyState title="No milestones" description="Milestones mark dates that matter, such as a beta or a release." /> : (
          <ul className="divide-y divide-white/60">
            {milestones.data?.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm">
                <div>
                  <p className="font-medium text-slate-900">{m.name} {m.is_overdue && <Badge color="red">Overdue</Badge>} {m.status !== "open" && <Badge color={m.status === "reached" ? "green" : "amber"}>{label(m.status)}</Badge>}</p>
                  {m.description && <p className="text-slate-600">{m.description}</p>}
                  <p className="text-xs text-slate-500">Due {formatDate(m.due_date)} · {m.done_count}/{m.item_count} items done</p>
                </div>
                {canManage && (
                  <div className="flex items-center gap-2">
                    <Select aria-label={`Status of ${m.name}`} value={m.status} onChange={(e) => setMsStatus.mutate({ id: m.id, status: e.target.value })} className="w-32">
                      <option value="open">Open</option><option value="reached">Reached</option><option value="missed">Missed</option>
                    </Select>
                    <Button variant="ghost" onClick={() => delMs.mutate(m.id)}>Delete</Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Modal open={newSprint} title="New sprint" onClose={() => setNewSprint(false)}>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); createSprint.mutate(); }}>
          <Field label="Name" htmlFor="sn"><Input id="sn" required minLength={2} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} autoFocus /></Field>
          <Field label="Goal" htmlFor="sg"><Textarea id="sg" rows={2} value={form.goal} onChange={(e) => setForm({ ...form, goal: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Start" htmlFor="ss"><Input id="ss" type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} /></Field>
            <Field label="End" htmlFor="se"><Input id="se" type="date" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} /></Field>
          </div>
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setNewSprint(false)}>Cancel</Button><Button type="submit" loading={createSprint.isPending}>Create</Button></div>
        </form>
      </Modal>
      <Modal open={newMilestone} title="New milestone" onClose={() => setNewMilestone(false)}>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); createMs.mutate(); }}>
          <Field label="Name" htmlFor="mn"><Input id="mn" required minLength={2} value={ms.name} onChange={(e) => setMs({ ...ms, name: e.target.value })} autoFocus /></Field>
          <Field label="Description" htmlFor="md"><Textarea id="md" rows={2} value={ms.description} onChange={(e) => setMs({ ...ms, description: e.target.value })} /></Field>
          <Field label="Due date" htmlFor="mdue"><Input id="mdue" type="date" required value={ms.due_date} onChange={(e) => setMs({ ...ms, due_date: e.target.value })} /></Field>
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setNewMilestone(false)}>Cancel</Button><Button type="submit" loading={createMs.isPending}>Create</Button></div>
        </form>
      </Modal>
      <Modal open={!!completing} title={`Complete ${completing?.name ?? ""}`} onClose={() => setCompleting(null)}>
        <p className="mb-3 text-sm text-slate-700">Unfinished items leave this sprint. Where should they go?</p>
        <Select aria-label="Move unfinished items to" value={moveTo} onChange={(e) => setMoveTo(e.target.value)}>
          <option value="">Back to the backlog</option>
          {sprints.data?.filter((s) => s.status === "planned").map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
        <div className="mt-4 flex justify-end gap-2"><Button variant="secondary" onClick={() => setCompleting(null)}>Cancel</Button><Button loading={complete.isPending} onClick={() => completing && complete.mutate(completing.id)}>Complete sprint</Button></div>
      </Modal>
    </div>
  );
}

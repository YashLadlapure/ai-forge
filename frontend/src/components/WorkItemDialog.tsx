"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Field, FormError, Input, Modal, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { label } from "@/lib/format";
import { useProjectId, useProjectMembers, useWorkflow } from "@/lib/hooks";
import { ITEM_TYPES, PRIORITIES, REQUIREMENT_KINDS, type Page, type WorkItem } from "@/lib/types";

const PARENTS: Record<string, string> = { story: "epic", task: "story,epic", subtask: "task,story,bug", bug: "epic,story" };

export function WorkItemDialog({
  open,
  onClose,
  types = ITEM_TYPES,
  defaultType = "task",
  defaultParent,
}: {
  open: boolean;
  onClose: () => void;
  types?: readonly string[];
  defaultType?: string;
  defaultParent?: string;
}) {
  const projectId = useProjectId();
  const qc = useQueryClient();
  const members = useProjectMembers();
  const workflow = useWorkflow();
  const [type, setType] = useState(defaultType);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [criteria, setCriteria] = useState("");
  const [kind, setKind] = useState("functional");
  const [priority, setPriority] = useState("medium");
  const [assignee, setAssignee] = useState("");
  const [points, setPoints] = useState("");
  const [parent, setParent] = useState(defaultParent ?? "");
  const [error, setError] = useState<string | null>(null);

  const parentTypes = PARENTS[type];
  const parents = useQuery({
    queryKey: ["parents", projectId, parentTypes],
    queryFn: () => api<Page<WorkItem>>(`/projects/${projectId}/work-items`, { query: { type: parentTypes, page_size: 200 } }),
    enabled: open && !!parentTypes,
  });

  const create = useMutation({
    mutationFn: () =>
      api<WorkItem>(`/projects/${projectId}/work-items`, {
        method: "POST",
        body: {
          type,
          title,
          description,
          acceptance_criteria: criteria,
          requirement_kind: type === "requirement" ? kind : undefined,
          priority,
          assignee_id: assignee || undefined,
          story_points: points === "" ? undefined : Number(points),
          parent_id: parentTypes && parent ? parent : undefined,
        },
      }),
    onSuccess: () => {
      for (const k of ["work-items", "board", "overview", "sprints", "activity", "parents"]) qc.invalidateQueries({ queryKey: [k] });
      setTitle("");
      setDescription("");
      setCriteria("");
      setPoints("");
      setError(null);
      onClose();
    },
    onError: (e) => setError(e.message),
  });

  void workflow;
  return (
    <Modal open={open} title="Create work item" onClose={onClose} wide>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          setError(null);
          create.mutate();
        }}
      >
        <FormError message={error} />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Type" htmlFor="wi-type">
            <Select id="wi-type" value={type} onChange={(e) => { setType(e.target.value); setParent(""); }}>
              {types.map((t) => (
                <option key={t} value={t}>{label(t)}</option>
              ))}
            </Select>
          </Field>
          <Field label="Priority" htmlFor="wi-priority">
            <Select id="wi-priority" value={priority} onChange={(e) => setPriority(e.target.value)}>
              {PRIORITIES.map((p) => (
                <option key={p} value={p}>{label(p)}</option>
              ))}
            </Select>
          </Field>
        </div>
        <Field label="Title" htmlFor="wi-title">
          <Input id="wi-title" value={title} onChange={(e) => setTitle(e.target.value)} required minLength={2} maxLength={300} autoFocus />
        </Field>
        <Field label="Description" htmlFor="wi-desc">
          <Textarea id="wi-desc" value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        {(type === "requirement" || type === "story") && (
          <Field label="Acceptance criteria" htmlFor="wi-ac">
            <Textarea id="wi-ac" rows={3} value={criteria} onChange={(e) => setCriteria(e.target.value)} />
          </Field>
        )}
        <div className="grid gap-4 sm:grid-cols-3">
          {type === "requirement" && (
            <Field label="Kind" htmlFor="wi-kind">
              <Select id="wi-kind" value={kind} onChange={(e) => setKind(e.target.value)}>
                {REQUIREMENT_KINDS.map((k) => (
                  <option key={k} value={k}>{label(k)}</option>
                ))}
              </Select>
            </Field>
          )}
          {type !== "requirement" && (
            <Field label="Assignee" htmlFor="wi-assignee">
              <Select id="wi-assignee" value={assignee} onChange={(e) => setAssignee(e.target.value)}>
                <option value="">Unassigned</option>
                {members.data?.map((m) => (
                  <option key={m.user_id} value={m.user_id}>{m.display_name}</option>
                ))}
              </Select>
            </Field>
          )}
          {["story", "task", "bug"].includes(type) && (
            <Field label="Story points" htmlFor="wi-points">
              <Input id="wi-points" type="number" min={0} max={1000} value={points} onChange={(e) => setPoints(e.target.value)} />
            </Field>
          )}
          {parentTypes && (
            <Field label="Parent" htmlFor="wi-parent">
              <Select id="wi-parent" value={parent} onChange={(e) => setParent(e.target.value)}>
                <option value="">None</option>
                {parents.data?.items.map((p) => (
                  <option key={p.id} value={p.id}>{p.key} {p.title}</option>
                ))}
              </Select>
            </Field>
          )}
        </div>
        <div className="flex justify-end gap-2 border-t border-white/60 pt-4">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={create.isPending}>Create</Button>
        </div>
      </form>
    </Modal>
  );
}

"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Field, FormError, Input, Modal, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { label } from "@/lib/format";
import { useWorkflow } from "@/lib/hooks";
import type { AgentInfo, AgentRun, AiModel, Artifact, Page } from "@/lib/types";

export interface RunPreset {
  task?: string;
  inputs?: string[];
  target?: string;
  feedback?: string;
}

export function RunDialog({ projectId, agent, preset, onClose }: { projectId: string; agent: AgentInfo; preset?: RunPreset; onClose: () => void }) {
  const qc = useQueryClient();
  const router = useRouter();
  const wf = useWorkflow();
  const artifacts = useQuery({ queryKey: ["artifacts", projectId, "all"], queryFn: () => api<Page<Artifact>>(`/projects/${projectId}/artifacts`, { query: { page_size: 100 } }) });
  const models = useQuery({ queryKey: ["ai-models"], queryFn: () => api<AiModel[]>("/ai/models") });
  const [f, setF] = useState({
    task: preset?.task ?? "", target: preset?.target ?? "", feedback: preset?.feedback ?? "", model_id: "", title: "", stage_key: "", submit: true, memory: true,
  });
  const [inputs, setInputs] = useState<string[]>(preset?.inputs ?? []);
  const [error, setError] = useState<string | null>(null);

  const targets = artifacts.data?.items.filter((a) => a.type === agent.artifact_type && a.can_edit && a.status !== "in_review" && a.status !== "archived") ?? [];
  const enabled = models.data?.filter((m) => m.enabled) ?? [];
  const run = useMutation({
    mutationFn: () => api<AgentRun>(`/projects/${projectId}/agents/${agent.key}/runs`, {
      method: "POST",
      body: {
        task: f.task, input_artifact_ids: inputs, target_artifact_id: f.target || undefined, feedback: f.feedback,
        model_id: f.model_id || undefined, title: f.target ? undefined : f.title || undefined, stage_key: f.target ? undefined : f.stage_key || undefined,
        submit_for_approval: f.submit, use_project_memory: f.memory,
      },
    }),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ["agent-runs"] }); onClose(); router.push(`/projects/${projectId}/agents/${r.id}`); },
    onError: (e) => setError(e.message),
  });

  return (
    <Modal open title={`Run ${agent.name}`} onClose={onClose} wide>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); setError(null); run.mutate(); }}>
        <FormError message={error} />
        {enabled.length === 0 && models.isSuccess && <p role="status" className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">No AI model is registered yet. An organization admin can add one in Settings.</p>}
        <Field label="What should it work on?" htmlFor="task" hint="Describe the goal or paste rough notes. Be specific about users, scope and constraints.">
          <Textarea id="task" rows={5} required minLength={3} maxLength={8000} value={f.task} onChange={(e) => setF({ ...f, task: e.target.value })} autoFocus />
        </Field>
        <fieldset>
          <legend className="mb-1 text-sm font-medium text-slate-800">Project material to read</legend>
          <div className="max-h-36 space-y-1 overflow-y-auto rounded-xl border border-white/60 bg-white/50 p-3 text-sm">
            {artifacts.data?.items.length === 0 && <p className="text-slate-500">No artifacts yet.</p>}
            {artifacts.data?.items.map((a) => (
              <label key={a.id} className="flex items-center gap-2">
                <input type="checkbox" checked={inputs.includes(a.id)} onChange={(e) => setInputs(e.target.checked ? [...inputs, a.id] : inputs.filter((x) => x !== a.id))} />
                {a.title} <span className="text-xs text-slate-500">{label(a.type)} · v{a.current_version}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Result" htmlFor="target">
            <Select id="target" value={f.target} onChange={(e) => setF({ ...f, target: e.target.value })}>
              <option value="">Create a new {label(agent.artifact_type)}</option>
              {targets.map((a) => <option key={a.id} value={a.id}>Revise: {a.title}</option>)}
            </Select>
          </Field>
          <Field label="Model" htmlFor="model">
            <Select id="model" value={f.model_id} onChange={(e) => setF({ ...f, model_id: e.target.value })}>
              <option value="">Default model</option>
              {enabled.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
            </Select>
          </Field>
        </div>
        {!f.target && (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Title" htmlFor="title"><Input id="title" placeholder={label(agent.artifact_type)} maxLength={200} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
            <Field label="Phase" htmlFor="stage"><Select id="stage" value={f.stage_key} onChange={(e) => setF({ ...f, stage_key: e.target.value })}><option value="">Not tied to a phase</option>{wf.data?.stages.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}</Select></Field>
          </div>
        )}
        <Field label="Feedback to address (optional)" htmlFor="feedback" hint="For a re-run: what the reviewer asked to change.">
          <Textarea id="feedback" rows={3} maxLength={4000} value={f.feedback} onChange={(e) => setF({ ...f, feedback: e.target.value })} />
        </Field>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.submit} onChange={(e) => setF({ ...f, submit: e.target.checked })} /> Send the result for approval automatically</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.memory} onChange={(e) => setF({ ...f, memory: e.target.checked })} /> Use approved project memory as extra context</label>
        <p className="text-xs text-slate-600">The agent reads only what you can read, and its output is saved as a draft. Nothing is approved until a person decides.</p>
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={run.isPending} disabled={enabled.length === 0}>Start run</Button></div>
      </form>
    </Modal>
  );
}

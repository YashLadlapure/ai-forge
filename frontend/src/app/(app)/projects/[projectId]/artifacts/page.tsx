"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArtifactStatusBadge } from "@/components/ArtifactBadges";
import { Button, Card, EmptyState, ErrorState, Field, FormError, Input, Modal, Pagination, Select, Spinner, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate, label } from "@/lib/format";
import { useProject, useProjectId, useWorkflow } from "@/lib/hooks";
import { ARTIFACT_TYPES, type Artifact, type Page } from "@/lib/types";

export default function ArtifactsPage() {
  const id = useProjectId();
  const router = useRouter();
  const qc = useQueryClient();
  const { data: project } = useProject();
  const wf = useWorkflow();
  const [f, setF] = useState({ q: "", type: "", status: "", stage_key: "" });
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [draft, setDraft] = useState({ type: "prd", title: "", stage_key: "", content: "" });
  const [error, setError] = useState<string | null>(null);
  const set = (p: Partial<typeof f>) => { setF({ ...f, ...p }); setPage(1); };

  const list = useQuery({
    queryKey: ["artifacts", id, f, page],
    queryFn: () => api<Page<Artifact>>(`/projects/${id}/artifacts`, { query: { ...f, page, page_size: 25 } }),
    placeholderData: keepPreviousData,
  });
  const create = useMutation({
    mutationFn: () => api<Artifact>(`/projects/${id}/artifacts`, { method: "POST", body: { ...draft, stage_key: draft.stage_key || undefined } }),
    onSuccess: (a) => { for (const k of ["artifacts", "workflow", "overview"]) qc.invalidateQueries({ queryKey: [k] }); router.push(`/projects/${id}/artifacts/${a.id}`); },
    onError: (e) => setError(e.message),
  });
  const canEdit = !!project && project.my_roles.some((r) => r !== "viewer");

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">Documents that move through draft, review and approval. Every save keeps a version.</p>
        {canEdit && <Button onClick={() => setCreating(true)}>New artifact</Button>}
      </div>
      <Card>
        <div className="grid gap-3 border-b border-white/60 p-4 sm:grid-cols-2 lg:grid-cols-4">
          <Input aria-label="Search" placeholder="Search by title" value={f.q} onChange={(e) => set({ q: e.target.value })} />
          <Select aria-label="Type" value={f.type} onChange={(e) => set({ type: e.target.value })}><option value="">All types</option>{ARTIFACT_TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}</Select>
          <Select aria-label="Status" value={f.status} onChange={(e) => set({ status: e.target.value })}><option value="">All statuses</option>{["draft", "in_review", "approved", "rejected", "archived"].map((s) => <option key={s} value={s}>{label(s)}</option>)}</Select>
          <Select aria-label="Phase" value={f.stage_key} onChange={(e) => set({ stage_key: e.target.value })}><option value="">All phases</option>{wf.data?.stages.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}</Select>
        </div>
        {list.isLoading ? <Spinner /> : list.isError ? <ErrorState error={list.error} onRetry={() => list.refetch()} /> : list.data!.items.length === 0 ? (
          <EmptyState title="No artifacts" description="Create the documents each phase needs, such as the PRD or architecture." />
        ) : (
          <ul className="divide-y divide-white/60">
            {list.data!.items.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm">
                <div>
                  <Link href={`/projects/${id}/artifacts/${a.id}`} className="font-medium text-slate-900 hover:underline">{a.title}</Link>
                  <p className="text-xs text-slate-500">{label(a.type)} · v{a.current_version} · {a.owner_name} · updated {formatDate(a.updated_at)}{a.stage_key && ` · ${wf.data?.stages.find((s) => s.key === a.stage_key)?.name ?? a.stage_key}`}</p>
                </div>
                <ArtifactStatusBadge status={a.status} />
              </li>
            ))}
          </ul>
        )}
        {list.data && <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />}
      </Card>
      <Modal open={creating} title="New artifact" onClose={() => setCreating(false)} wide>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); setError(null); create.mutate(); }}>
          <FormError message={error} />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Type" htmlFor="at"><Select id="at" value={draft.type} onChange={(e) => setDraft({ ...draft, type: e.target.value })}>{ARTIFACT_TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}</Select></Field>
            <Field label="Phase" htmlFor="ap"><Select id="ap" value={draft.stage_key} onChange={(e) => setDraft({ ...draft, stage_key: e.target.value })}><option value="">Not tied to a phase</option>{wf.data?.stages.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}</Select></Field>
          </div>
          <Field label="Title" htmlFor="atitle"><Input id="atitle" required minLength={2} value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} autoFocus /></Field>
          <Field label="Content" htmlFor="acontent" hint="Plain text or Markdown."><Textarea id="acontent" rows={10} value={draft.content} onChange={(e) => setDraft({ ...draft, content: e.target.value })} /></Field>
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setCreating(false)}>Cancel</Button><Button type="submit" loading={create.isPending}>Create</Button></div>
        </form>
      </Modal>
    </>
  );
}

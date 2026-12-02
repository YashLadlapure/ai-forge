"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Badge, Button, Card, CardHeader, ErrorState, Field, FormError, Input, Select, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime, label } from "@/lib/format";
import { useProject, useProjectId } from "@/lib/hooks";
import { ARTIFACT_TYPES, type MemoryHit, type MemoryStatus, type Page, type RagEval } from "@/lib/types";

function Status({ id, canManage }: { id: string; canManage: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["memory-status", id], queryFn: () => api<MemoryStatus>(`/projects/${id}/rag/status`) });
  const [error, setError] = useState<string | null>(null);
  const reindex = useMutation({
    mutationFn: () => api<MemoryStatus>(`/projects/${id}/rag/reindex`, { method: "POST" }),
    onSuccess: (s) => { setError(null); qc.setQueryData(["memory-status", id], s); },
    onError: (e) => setError(e.message),
  });
  return (
    <Card>
      <CardHeader title="Index" action={canManage ? <Button variant="secondary" loading={reindex.isPending} onClick={() => reindex.mutate()}>Rebuild index</Button> : undefined} />
      <div className="space-y-2 p-5 text-sm">
        <FormError message={error} />
        {q.isLoading ? <Spinner /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : (
          <dl className="grid gap-3 sm:grid-cols-4">
            <div><dt className="text-xs uppercase text-slate-500">Documents indexed</dt><dd>{q.data!.indexed_documents}</dd></div>
            <div><dt className="text-xs uppercase text-slate-500">Chunks</dt><dd>{q.data!.chunks}</dd></div>
            <div><dt className="text-xs uppercase text-slate-500">Waiting to be indexed</dt><dd>{q.data!.pending_documents}</dd></div>
            <div><dt className="text-xs uppercase text-slate-500">Embedding model</dt><dd className="break-all">{q.data!.embed_model}</dd></div>
          </dl>
        )}
        <p className="text-xs text-slate-600">Memory only returns what the signed-in person may read. By default it uses approved versions.</p>
      </div>
    </Card>
  );
}

function Search({ id }: { id: string }) {
  const [query, setQuery] = useState("");
  const [approvedOnly, setApprovedOnly] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const search = useMutation({
    mutationFn: () => api<MemoryHit[]>(`/projects/${id}/rag/search`, { method: "POST", body: { query, k: 8, approved_only: approvedOnly } }),
    onError: (e) => setError(e.message),
    onSuccess: () => setError(null),
  });
  return (
    <Card>
      <CardHeader title="Search project memory" />
      <div className="space-y-4 p-5 text-sm">
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); search.mutate(); }}>
          <Field label="Question or keywords" htmlFor="mq"><Input id="mq" required minLength={2} maxLength={2000} value={query} onChange={(e) => setQuery(e.target.value)} className="w-96 max-w-full" /></Field>
          <label className="flex items-center gap-2 pb-2"><input type="checkbox" checked={approvedOnly} onChange={(e) => setApprovedOnly(e.target.checked)} /> Approved only</label>
          <Button type="submit" loading={search.isPending}>Search</Button>
        </form>
        <FormError message={error} />
        {search.data && search.data.length === 0 && <p className="text-slate-600">No matching passages. Try other words, or check that documents are approved.</p>}
        <ul className="space-y-3">
          {search.data?.map((h, i) => (
            <li key={i} className="rounded-xl border border-white/60 bg-white/50 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Link href={`/projects/${id}/artifacts/${h.artifact_id}`} className="font-medium text-indigo-700 hover:underline">{h.artifact_title} <span className="text-xs text-slate-500">v{h.version}{h.heading && ` > ${h.heading}`}</span></Link>
                <span className="flex items-center gap-2 text-xs text-slate-500"><Badge color="slate">{label(h.artifact_status)}</Badge>score {h.score.toFixed(2)}</span>
              </div>
              <p className="mt-1 whitespace-pre-wrap text-slate-700">{h.text.length > 500 ? `${h.text.slice(0, 500)}…` : h.text}</p>
            </li>
          ))}
        </ul>
      </div>
    </Card>
  );
}

function Import({ id }: { id: string }) {
  const qc = useQueryClient();
  const [type, setType] = useState("other");
  const [title, setTitle] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const upload = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("file", file!);
      fd.append("type", type);
      if (title) fd.append("title", title);
      return api<{ id: string; title: string }>(`/projects/${id}/documents`, { method: "POST", body: fd });
    },
    onSuccess: (a) => { setError(null); setDone(a.title); setFile(null); setTitle(""); qc.invalidateQueries({ queryKey: ["artifacts"] }); qc.invalidateQueries({ queryKey: ["memory-status", id] }); },
    onError: (e) => { setDone(null); setError(e.message); },
  });
  return (
    <Card>
      <CardHeader title="Import a document" />
      <form className="space-y-3 p-5 text-sm" onSubmit={(e) => { e.preventDefault(); upload.mutate(); }}>
        <FormError message={error} />
        {done && <p role="status" className="rounded-md bg-emerald-50 px-3 py-2 text-emerald-800">Imported “{done}” as a draft artifact. It joins project memory once it is approved.</p>}
        <div className="flex flex-wrap items-end gap-2">
          <Field label="File (txt, md, pdf, docx; up to 5 MB)" htmlFor="doc-file"><input id="doc-file" type="file" required accept=".txt,.md,.markdown,.pdf,.docx" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block text-sm" /></Field>
          <Field label="Type" htmlFor="doc-type"><Select id="doc-type" value={type} onChange={(e) => setType(e.target.value)}>{ARTIFACT_TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}</Select></Field>
          <Field label="Title (optional)" htmlFor="doc-title"><Input id="doc-title" maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} /></Field>
          <Button type="submit" loading={upload.isPending} disabled={!file}>Import</Button>
        </div>
        <p className="text-xs text-slate-600">Only the extracted text is kept, not the original file. Scanned PDFs without a text layer cannot be read.</p>
      </form>
    </Card>
  );
}

function Evaluation({ id }: { id: string }) {
  const qc = useQueryClient();
  const past = useQuery({ queryKey: ["memory-evals", id], queryFn: () => api<Page<RagEval>>(`/projects/${id}/rag/evaluations`) });
  const docs = useQuery({ queryKey: ["artifacts", id, "all"], queryFn: () => api<Page<{ id: string; title: string }>>(`/projects/${id}/artifacts`, { query: { page_size: 100 } }) });
  const [question, setQuestion] = useState("");
  const [expected, setExpected] = useState("");
  const [cases, setCases] = useState<{ question: string; expected_artifact_ids: string[] }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const run = useMutation({
    mutationFn: () => api<RagEval>(`/projects/${id}/rag/evaluations`, { method: "POST", body: { cases, k: 5, approved_only: true } }),
    onSuccess: () => { setError(null); qc.invalidateQueries({ queryKey: ["memory-evals", id] }); },
    onError: (e) => setError(e.message),
  });
  return (
    <Card>
      <CardHeader title="Retrieval evaluation" />
      <div className="space-y-4 p-5 text-sm">
        <p className="text-slate-600">Write questions and pick the document that should answer each. Results are recall@5 and mean reciprocal rank over your cases.</p>
        <FormError message={error} />
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); setCases([...cases, { question, expected_artifact_ids: [expected] }]); setQuestion(""); }}>
          <Field label="Question" htmlFor="eq"><Input id="eq" required minLength={2} value={question} onChange={(e) => setQuestion(e.target.value)} className="w-80 max-w-full" /></Field>
          <Field label="Expected document" htmlFor="ed"><Select id="ed" required value={expected} onChange={(e) => setExpected(e.target.value)}><option value="">Choose…</option>{docs.data?.items.map((a) => <option key={a.id} value={a.id}>{a.title}</option>)}</Select></Field>
          <Button type="submit" variant="secondary">Add case</Button>
        </form>
        {cases.length > 0 && (
          <div className="space-y-2">
            <ul className="list-disc pl-5 text-slate-700">{cases.map((c, i) => <li key={i}>{c.question}</li>)}</ul>
            <div className="flex gap-2"><Button loading={run.isPending} onClick={() => run.mutate()}>Run evaluation ({cases.length})</Button><Button variant="ghost" onClick={() => setCases([])}>Clear</Button></div>
          </div>
        )}
        {past.isError && <p className="text-slate-600">Only project managers can see or run evaluations.</p>}
        {past.data && past.data.items.length > 0 && (
          <table className="w-full text-left"><thead className="border-b border-white/60 text-xs uppercase text-slate-500"><tr><th className="py-2">When</th><th>Cases</th><th>Recall@{past.data.items[0].k}</th><th>MRR</th><th>Embedder</th></tr></thead>
            <tbody className="divide-y divide-white/60">{past.data.items.map((e) => <tr key={e.id}><td className="py-2">{formatDateTime(e.created_at)}</td><td>{e.case_count}</td><td>{e.recall_at_k.toFixed(2)}</td><td>{e.mrr.toFixed(2)}</td><td className="break-all">{e.embed_model}</td></tr>)}</tbody></table>
        )}
      </div>
    </Card>
  );
}

export default function MemoryPage() {
  const id = useProjectId();
  const { data: project } = useProject();
  const canManage = !!project && (project.my_roles.includes("project_manager") || project.capabilities.can_manage_members);
  return (
    <div className="space-y-6">
      <Status id={id} canManage={canManage} />
      <Search id={id} />
      <Import id={id} />
      {canManage && <Evaluation id={id} />}
    </div>
  );
}

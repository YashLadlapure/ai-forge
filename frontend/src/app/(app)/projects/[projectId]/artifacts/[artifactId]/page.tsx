"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { ArtifactStatusBadge } from "@/components/ArtifactBadges";
import { Badge, Button, Card, CardHeader, ConfirmDialog, EmptyState, ErrorState, Field, FormError, Input, Select, Spinner, Textarea } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { formatDateTime, label } from "@/lib/format";
import { useProjectId, useProjectMembers } from "@/lib/hooks";
import { PROJECT_ROLES, type Artifact, type ArtifactRel, type CommentT, type Diff, type PermissionRule, type Provenance, type Version } from "@/lib/types";

const RELATION_KINDS = ["derived_from", "implements", "verifies", "relates"];

export default function ArtifactDetailPage() {
  const id = useProjectId();
  const { artifactId } = useParams<{ artifactId: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const base = `/projects/${id}/artifacts/${artifactId}`;
  const key = ["artifact", artifactId];
  const refresh = () => {
    for (const k of ["artifact", "artifact-versions", "artifacts", "workflow", "overview", "approvals", "artifact-rels", "artifact-perms", "artifact-comments", "artifact-prov"]) qc.invalidateQueries({ queryKey: [k] });
  };

  const q = useQuery({ queryKey: key, queryFn: () => api<Artifact>(base) });
  const versions = useQuery({ queryKey: ["artifact-versions", artifactId], queryFn: () => api<Version[]>(`${base}/versions`) });
  const rels = useQuery({ queryKey: ["artifact-rels", artifactId], queryFn: () => api<ArtifactRel[]>(`${base}/relationships`) });
  const prov = useQuery({ queryKey: ["artifact-prov", artifactId], queryFn: () => api<Provenance[]>(`${base}/provenance`) });
  const comments = useQuery({ queryKey: ["artifact-comments", artifactId], queryFn: () => api<CommentT[]>(`${base}/comments`) });

  const [editing, setEditing] = useState(false);
  const [content, setContent] = useState("");
  const [note, setNote] = useState("");
  const [baseVersion, setBaseVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const [diffTo, setDiffTo] = useState<{ from: number; to: number } | null>(null);
  const [comment, setComment] = useState("");
  const [confirmArchive, setConfirmArchive] = useState(false);


  const diff = useQuery({
    queryKey: ["artifact-diff", artifactId, diffTo],
    queryFn: () => api<Diff>(`${base}/diff`, { query: { from: diffTo!.from, to: diffTo!.to } }),
    enabled: !!diffTo,
  });

  const save = useMutation({
    mutationFn: () => api<Artifact>(`${base}/revisions`, { method: "POST", body: { base_version: baseVersion, content, change_note: note } }),
    onSuccess: () => { setEditing(false); setNote(""); setError(null); setConflict(false); refresh(); },
    onError: (e) => { if (e instanceof ApiError && e.status === 409) setConflict(true); setError(e.message); },
  });
  const submit = useMutation({
    mutationFn: () => api<Artifact>(`${base}/submit`, { method: "POST" }),
    onSuccess: () => { setError(null); refresh(); },
    onError: (e) => setError(e.message),
  });
  const archive = useMutation({
    mutationFn: () => api(base, { method: "DELETE" }),
    onSuccess: () => { refresh(); router.push(`/projects/${id}/artifacts`); },
    onError: (e) => { setConfirmArchive(false); setError(e.message); },
  });
  const addComment = useMutation({
    mutationFn: () => api(`${base}/comments`, { method: "POST", body: { body: comment } }),
    onSuccess: () => { setComment(""); refresh(); },
    onError: (e) => setError(e.message),
  });

  if (q.isLoading) return <Spinner />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const art = q.data!;
  const locked = art.status === "in_review" || art.status === "archived";

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="space-y-6 lg:col-span-2">
        <Card className="p-5">
          <Link href={`/projects/${id}/artifacts`} className="text-sm text-slate-500 hover:underline">Artifacts</Link>
          <div className="mt-1 flex flex-wrap items-center gap-3">
            <h2 className="text-lg font-semibold text-slate-900">{art.title}</h2>
            <ArtifactStatusBadge status={art.status} />
            <Badge>{label(art.type)}</Badge>
            <span className="text-sm text-slate-600">v{art.current_version}{art.approved_version && ` · approved v${art.approved_version}`}</span>
          </div>
          <p className="mt-1 text-xs text-slate-500">Owner {art.owner_name} · updated {formatDateTime(art.updated_at)}</p>
          <FormError message={error} />
          {conflict && (
            <div role="alert" className="mt-3 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
              Someone saved a newer version while you were editing. Copy your changes, reload the latest version and apply them again.
              <div className="mt-2"><Button variant="secondary" onClick={() => { setEditing(false); setConflict(false); setError(null); refresh(); }}>Discard mine and reload</Button></div>
            </div>
          )}
          <div className="mt-4 flex flex-wrap gap-2">
            {art.can_edit && !locked && !editing && <Button onClick={() => { setContent(art.content ?? ""); setBaseVersion(art.current_version); setEditing(true); }}>Edit</Button>}
            {art.can_edit && (art.status === "draft" || art.status === "rejected") && !editing && <Button variant="secondary" onClick={() => submit.mutate()} loading={submit.isPending}>Submit for approval</Button>}
            {art.can_edit && art.status !== "archived" && !editing && <Button variant="ghost" onClick={() => setConfirmArchive(true)}>Archive</Button>}
          </div>
          {art.status === "in_review" && <p className="mt-2 text-sm text-slate-600">This version is waiting for approval. It cannot be edited until a decision is made.</p>}
        </Card>

        <Card>
          <CardHeader title="Content" />
          {editing ? (
            <form className="space-y-4 p-5" onSubmit={(e) => { e.preventDefault(); setError(null); save.mutate(); }}>
              <Field label="Content" htmlFor="content"><Textarea id="content" rows={18} value={content} onChange={(e) => setContent(e.target.value)} className="font-mono text-sm" /></Field>
              <Field label="What changed" htmlFor="note" hint="A short note saved with the version."><Input id="note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} /></Field>
              <div className="flex gap-2"><Button type="submit" loading={save.isPending}>Save new version</Button><Button type="button" variant="secondary" onClick={() => { setEditing(false); setError(null); setConflict(false); }}>Cancel</Button></div>
            </form>
          ) : art.content ? (
            <pre className="whitespace-pre-wrap break-words p-5 font-mono text-sm text-slate-800">{art.content}</pre>
          ) : <EmptyState title="No content yet" description="Edit the artifact to add its content." />}
        </Card>

        <Card>
          <CardHeader title="Discussion" />
          <div className="space-y-3 p-5">
            {comments.data?.length === 0 && <p className="text-sm text-slate-500">No comments yet.</p>}
            {comments.data?.map((c) => (
              <div key={c.id} className="text-sm"><p className="whitespace-pre-wrap">{c.body}</p><p className="text-xs text-slate-500">{c.author_name} · {formatDateTime(c.created_at)}</p></div>
            ))}
            <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); if (comment.trim()) addComment.mutate(); }}>
              <Textarea aria-label="Add a comment" rows={2} value={comment} onChange={(e) => setComment(e.target.value)} maxLength={4000} />
              <Button type="submit" variant="secondary" loading={addComment.isPending} disabled={!comment.trim()}>Comment</Button>
            </form>
          </div>
        </Card>
      </div>

      <div className="space-y-6">
        <Card>
          <CardHeader title="Versions" />
          {versions.isLoading ? <Spinner /> : (
            <ul className="divide-y divide-white/60 text-sm">
              {versions.data?.map((v, i, all) => (
                <li key={v.number} className="px-5 py-3">
                  <p className="font-medium">v{v.number}{v.number === art.approved_version && <span className="ml-2"><Badge color="green">Approved</Badge></span>}</p>
                  {v.change_note && <p className="text-slate-600">{v.change_note}</p>}
                  <p className="text-xs text-slate-500">{v.author_name} · {formatDateTime(v.created_at)}</p>
                  {i < all.length - 1 && <button className="mt-1 text-xs text-indigo-700 hover:underline" onClick={() => setDiffTo({ from: all[i + 1].number, to: v.number })}>Compare with v{all[i + 1].number}</button>}
                </li>
              ))}
            </ul>
          )}
          {diffTo && (
            <div className="border-t border-white/60 p-5">
              <p className="mb-2 text-sm font-medium">v{diffTo.from} → v{diffTo.to}{diff.data && <span className="ml-2 text-xs text-slate-500">+{diff.data.added} −{diff.data.removed}</span>}</p>
              {diff.isLoading ? <Spinner /> : diff.isError ? <ErrorState error={diff.error} /> : (
                <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-white/70 p-3 font-mono text-xs">
                  {diff.data!.diff.split("\n").map((l, i) => <span key={i} className={l.startsWith("+") ? "block bg-emerald-100" : l.startsWith("-") ? "block bg-rose-100" : "block"}>{l}</span>)}
                </pre>
              )}
              <button className="mt-2 text-xs text-slate-600 hover:underline" onClick={() => setDiffTo(null)}>Close comparison</button>
            </div>
          )}
        </Card>
        {prov.data && prov.data.length > 0 && (
          <Card>
            <CardHeader title="AI provenance" />
            <ul className="divide-y divide-white/60 text-sm">
              {prov.data.map((p) => (
                <li key={p.run_id} className="px-5 py-3">
                  <Link className="font-medium hover:underline" href={`/projects/${id}/agents/${p.run_id}`}>{p.agent_name}</Link>
                  <p className="text-xs text-slate-500">v{p.version_number} · {p.provider}/{p.model} · {p.prompt_version} · requested by {p.requested_by_name}</p>
                </li>
              ))}
            </ul>
          </Card>
        )}
        <Relationships projectId={id} artifactId={artifactId} items={rels.data ?? []} canEdit={art.can_edit} onChange={refresh} />
        <Permissions base={base} artifactId={artifactId} onChange={refresh} />
      </div>
      <ConfirmDialog open={confirmArchive} title="Archive this artifact?" message="It leaves the active list and can no longer be edited. Its versions are kept." confirmLabel="Archive" onConfirm={() => archive.mutate()} onCancel={() => setConfirmArchive(false)} />
    </div>
  );
}

function Relationships({ projectId, artifactId, items, canEdit, onChange }: { projectId: string; artifactId: string; items: ArtifactRel[]; canEdit: boolean; onChange: () => void }) {
  const base = `/projects/${projectId}/artifacts/${artifactId}/relationships`;
  const all = useQuery({ queryKey: ["artifacts", projectId, "all"], queryFn: () => api<{ items: Artifact[] }>(`/projects/${projectId}/artifacts`, { query: { page_size: 100 } }), enabled: canEdit });
  const [to, setTo] = useState("");
  const [kind, setKind] = useState("relates");
  const [error, setError] = useState<string | null>(null);
  const add = useMutation({ mutationFn: () => api(base, { method: "POST", body: { to_id: to, kind } }), onSuccess: () => { setTo(""); setError(null); onChange(); }, onError: (e) => setError(e.message) });
  const remove = useMutation({ mutationFn: (rid: string) => api(`${base}/${rid}`, { method: "DELETE" }), onSuccess: onChange, onError: (e) => setError(e.message) });
  return (
    <Card>
      <CardHeader title="Related artifacts" />
      <div className="space-y-2 p-5 text-sm">
        <FormError message={error} />
        {items.length === 0 && <p className="text-slate-500">None yet.</p>}
        {items.map((r) => (
          <div key={r.id} className="flex items-center justify-between gap-2">
            <span>{r.direction === "incoming" ? `${label(r.kind)} by ` : `${label(r.kind)} `}<Link className="font-medium hover:underline" href={`/projects/${projectId}/artifacts/${r.other_id}`}>{r.other_title}</Link></span>
            {canEdit && <button className="text-xs text-slate-500 hover:underline" onClick={() => remove.mutate(r.id)}>Remove</button>}
          </div>
        ))}
        {canEdit && (
          <form className="flex flex-wrap gap-2 pt-2" onSubmit={(e) => { e.preventDefault(); if (to) add.mutate(); }}>
            <Select aria-label="Relationship" value={kind} onChange={(e) => setKind(e.target.value)} className="w-36">{RELATION_KINDS.map((k) => <option key={k} value={k}>{label(k)}</option>)}</Select>
            <Select aria-label="Artifact" value={to} onChange={(e) => setTo(e.target.value)} className="min-w-0 flex-1"><option value="">Choose artifact</option>{all.data?.items.filter((x) => x.id !== artifactId).map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}</Select>
            <Button type="submit" variant="secondary" disabled={!to} loading={add.isPending}>Link</Button>
          </form>
        )}
      </div>
    </Card>
  );
}

function Permissions({ base, artifactId, onChange }: { base: string; artifactId: string; onChange: () => void }) {
  const members = useProjectMembers();
  const q = useQuery({ queryKey: ["artifact-perms", artifactId], queryFn: () => api<PermissionRule[]>(`${base}/permissions`), retry: false });
  const [draft, setDraft] = useState<PermissionRule[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rule, setRule] = useState<PermissionRule>({ subject_type: "role", subject: "viewer", action: "view", effect: "deny" });
  const save = useMutation({
    mutationFn: (rules: PermissionRule[]) => api<PermissionRule[]>(`${base}/permissions`, { method: "PUT", body: rules }),
    onSuccess: () => { setDraft(null); setError(null); onChange(); },
    onError: (e) => setError(e.message),
  });
  // Only the owner and project managers can read or change the rules; others get 403 and see nothing.
  if (q.isError || q.isLoading) return null;
  const rules = draft ?? q.data ?? [];
  const who = (r: PermissionRule) => r.subject_type === "role" ? label(r.subject) : members.data?.find((m) => m.user_id === r.subject)?.display_name ?? r.subject;
  return (
    <Card>
      <CardHeader title="Access" />
      <div className="space-y-2 p-5 text-sm">
        <p className="text-slate-600">By default everyone in the project can view, and non-viewers can edit. Add rules to narrow that. A deny always wins.</p>
        <FormError message={error} />
        {rules.map((r, i) => (
          <div key={i} className="flex items-center justify-between gap-2">
            <span><Badge color={r.effect === "deny" ? "red" : "green"}>{label(r.effect)}</Badge> {label(r.action)} · {who(r)}</span>
            <button className="text-xs text-slate-500 hover:underline" onClick={() => setDraft(rules.filter((_, j) => j !== i))}>Remove</button>
          </div>
        ))}
        <div className="flex flex-wrap gap-2 pt-2">
          <Select aria-label="Rule effect" value={rule.effect} onChange={(e) => setRule({ ...rule, effect: e.target.value as "allow" | "deny" })} className="w-24"><option value="deny">Deny</option><option value="allow">Allow</option></Select>
          <Select aria-label="Rule action" value={rule.action} onChange={(e) => setRule({ ...rule, action: e.target.value as "view" | "edit" })} className="w-24"><option value="view">View</option><option value="edit">Edit</option></Select>
          <Select aria-label="Rule subject" value={`${rule.subject_type}:${rule.subject}`} onChange={(e) => { const [t, ...s] = e.target.value.split(":"); setRule({ ...rule, subject_type: t as "role" | "user", subject: s.join(":") }); }} className="min-w-0 flex-1">
            <optgroup label="Roles">{PROJECT_ROLES.map((r) => <option key={r} value={`role:${r}`}>{label(r)}</option>)}</optgroup>
            <optgroup label="People">{members.data?.map((m) => <option key={m.user_id} value={`user:${m.user_id}`}>{m.display_name}</option>)}</optgroup>
          </Select>
          <Button variant="secondary" onClick={() => setDraft([...rules, rule])}>Add rule</Button>
        </div>
        {draft && <div className="flex gap-2"><Button onClick={() => save.mutate(draft)} loading={save.isPending}>Save rules</Button><Button variant="ghost" onClick={() => { setDraft(null); setError(null); }}>Cancel</Button></div>}
      </div>
    </Card>
  );
}

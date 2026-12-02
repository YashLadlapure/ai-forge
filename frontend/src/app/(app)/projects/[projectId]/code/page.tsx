"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card, CardHeader, ConfirmDialog, Field, FormError, Input, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useProject, useProjectId } from "@/lib/hooks";
import type { RepoLink } from "@/lib/types";

export default function CodePage() {
  const id = useProjectId();
  const qc = useQueryClient();
  const { data: project } = useProject();
  const canManage = !!project && project.my_roles.includes("project_manager");
  const repos = useQuery({ queryKey: ["repos", id], queryFn: () => api<RepoLink[]>(`/projects/${id}/repositories`) });
  const [name, setName] = useState("");
  const [created, setCreated] = useState<RepoLink | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [removing, setRemoving] = useState<RepoLink | null>(null);
  const link = useMutation({
    mutationFn: () => api<RepoLink>(`/projects/${id}/repositories`, { method: "POST", body: { repo_full_name: name } }),
    onSuccess: (r) => { setError(null); setCreated(r); setName(""); qc.invalidateQueries({ queryKey: ["repos", id] }); },
    onError: (e) => setError(e.message),
  });
  const unlink = useMutation({
    mutationFn: (rid: string) => api(`/projects/${id}/repositories/${rid}`, { method: "DELETE" }),
    onSuccess: () => { setRemoving(null); qc.invalidateQueries({ queryKey: ["repos", id] }); },
    onError: (e) => { setRemoving(null); setError(e.message); },
  });
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader title="Repositories" />
        <div className="space-y-3 p-5 text-sm">
          <FormError message={error} />
          {repos.isLoading ? <Spinner /> : repos.data?.length === 0 ? <p className="text-slate-600">No repository linked yet.</p> : (
            <ul className="divide-y divide-white/60">
              {repos.data?.map((r) => (
                <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <span><a href={r.url} target="_blank" rel="noreferrer noopener" className="font-medium text-indigo-700 hover:underline">{r.repo_full_name}</a> <span className="text-xs text-slate-500">default branch {r.default_branch} · linked {formatDateTime(r.created_at)}</span></span>
                  {canManage && <Button variant="ghost" onClick={() => setRemoving(r)}>Unlink</Button>}
                </li>
              ))}
            </ul>
          )}
          {canManage && (
            <form className="flex flex-wrap items-end gap-2 border-t border-white/60 pt-4" onSubmit={(e) => { e.preventDefault(); setCreated(null); link.mutate(); }}>
              <Field label="Repository (owner/name)" htmlFor="repo"><Input id="repo" required placeholder="octo/shop" value={name} onChange={(e) => setName(e.target.value)} className="w-72" /></Field>
              <Button type="submit" loading={link.isPending}>Link repository</Button>
            </form>
          )}
          {created?.webhook_secret && (
            <div role="status" className="space-y-1 rounded-xl bg-amber-50 p-4 text-amber-900">
              <p className="font-medium">Set up the webhook in GitHub now. The secret is shown only once.</p>
              <p>Repository settings → Webhooks → Add webhook. Content type <code>application/json</code>. Events: Pull requests, Pushes, Check runs.</p>
              <p>Payload URL: <code className="break-all">{created.webhook_url}</code></p>
              <p>Secret: <code className="break-all">{created.webhook_secret}</code></p>
            </div>
          )}
          <p className="text-xs text-slate-600">Pull requests, branches and commits whose title, branch or message contain a work item key (for example BOOK-12) are linked to that item automatically. The platform only reads from GitHub; it never pushes, merges or comments.</p>
        </div>
      </Card>
      <ConfirmDialog open={!!removing} title="Unlink repository" message={`Unlink ${removing?.repo_full_name}? Its links on work items are removed.`} confirmLabel="Unlink" onConfirm={() => removing && unlink.mutate(removing.id)} onCancel={() => setRemoving(null)} />
    </div>
  );
}

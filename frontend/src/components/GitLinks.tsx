"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, CardHeader, FormError, Input, Select } from "@/components/ui";
import { api } from "@/lib/api";
import type { GitLinkT, RepoLink } from "@/lib/types";

const STATE_COLOR = { open: "green", merged: "indigo", closed: "slate", draft: "amber", "": "slate" } as const;
const CI_COLOR = { success: "green", failure: "red", pending: "amber", "": "slate" } as const;

export function GitLinks({ projectId, itemId, canEdit }: { projectId: string; itemId: string; canEdit: boolean }) {
  const qc = useQueryClient();
  const base = `/projects/${projectId}/work-items/${itemId}/git-links`;
  const links = useQuery({ queryKey: ["git-links", projectId, itemId], queryFn: () => api<GitLinkT[]>(base) });
  const repos = useQuery({ queryKey: ["repos", projectId], queryFn: () => api<RepoLink[]>(`/projects/${projectId}/repositories`) });
  const [f, setF] = useState({ repository_id: "", kind: "pull_request", ref: "" });
  const [error, setError] = useState<string | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["git-links", projectId, itemId] });
  const add = useMutation({
    mutationFn: () => api(base, { method: "POST", body: { ...f, repository_id: f.repository_id || repos.data?.[0]?.id } }),
    onSuccess: () => { setError(null); setF({ ...f, ref: "" }); refresh(); },
    onError: (e) => setError(e.message),
  });
  const remove = useMutation({ mutationFn: (lid: string) => api(`${base}/${lid}`, { method: "DELETE" }), onSuccess: refresh, onError: (e) => setError(e.message) });
  if (!links.data?.length && !repos.data?.length) return null; // nothing linked and no repository to link to
  return (
    <Card>
      <CardHeader title="Code" />
      <div className="space-y-3 p-5 text-sm">
        <FormError message={error} />
        {links.data?.length === 0 && <p className="text-slate-600">No branch, commit or pull request linked.</p>}
        <ul className="space-y-2">
          {links.data?.map((l) => (
            <li key={l.id} className="flex flex-wrap items-center justify-between gap-2">
              <span>
                <a href={l.url} target="_blank" rel="noreferrer noopener" className="text-indigo-700 hover:underline">{l.title || `${l.repo_full_name} ${l.ref}`}</a>
                <span className="block text-xs text-slate-500">{l.repo_full_name} · {l.kind.replace("_", " ")}</span>
              </span>
              <span className="flex items-center gap-1">
                {l.state && <Badge color={STATE_COLOR[l.state as keyof typeof STATE_COLOR] ?? "slate"}>{l.state}</Badge>}
                {l.ci_state && <Badge color={CI_COLOR[l.ci_state as keyof typeof CI_COLOR] ?? "slate"}>CI {l.ci_state}</Badge>}
                {canEdit && <Button variant="ghost" aria-label={`Remove link ${l.ref}`} onClick={() => remove.mutate(l.id)}>Remove</Button>}
              </span>
            </li>
          ))}
        </ul>
        {canEdit && repos.data && repos.data.length > 0 && (
          <form className="flex flex-wrap items-end gap-2 border-t border-white/60 pt-3" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
            <Select aria-label="Repository" value={f.repository_id || repos.data[0].id} onChange={(e) => setF({ ...f, repository_id: e.target.value })} className="w-44">{repos.data.map((r) => <option key={r.id} value={r.id}>{r.repo_full_name}</option>)}</Select>
            <Select aria-label="Kind" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })} className="w-36"><option value="pull_request">Pull request</option><option value="branch">Branch</option><option value="commit">Commit</option></Select>
            <Input aria-label="Number, branch name or commit" required placeholder={f.kind === "pull_request" ? "42" : f.kind === "branch" ? "feature/BOOK-1" : "abc1234"} value={f.ref} onChange={(e) => setF({ ...f, ref: e.target.value })} className="w-40" />
            <Button type="submit" variant="secondary" loading={add.isPending}>Link</Button>
          </form>
        )}
      </div>
    </Card>
  );
}

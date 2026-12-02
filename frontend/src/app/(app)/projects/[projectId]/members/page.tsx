"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card, CardHeader, ErrorState, FormError, Select, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { label } from "@/lib/format";
import { useProject, useProjectId } from "@/lib/hooks";
import { PROJECT_ROLES, type ProjectMember } from "@/lib/types";

export default function MembersPage() {
  const id = useProjectId();
  const qc = useQueryClient();
  const { user } = useAuth();
  const { data: project } = useProject();
  const [error, setError] = useState<string | null>(null);
  const [newUser, setNewUser] = useState("");
  const [newRole, setNewRole] = useState("developer");

  const members = useQuery({ queryKey: ["members", id], queryFn: () => api<ProjectMember[]>(`/projects/${id}/members`) });
  const people = useQuery({
    queryKey: ["org-people"],
    queryFn: () => api<ProjectMember[]>("/org/people"),
    enabled: !!project?.capabilities.can_manage_members,
  });

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["members", id] });
    qc.invalidateQueries({ queryKey: ["project", id] });
    qc.invalidateQueries({ queryKey: ["activity", id] });
  };
  const onError = (e: Error) => setError(e.message);

  const add = useMutation({
    mutationFn: () => api(`/projects/${id}/members`, { method: "POST", body: { user_id: newUser, roles: [newRole] } }),
    onSuccess: () => { setError(null); setNewUser(""); refresh(); },
    onError,
  });
  const setRole = useMutation({
    mutationFn: (v: { user_id: string; role: string }) =>
      api(`/projects/${id}/members/${v.user_id}`, { method: "PATCH", body: { roles: [v.role] } }),
    onSuccess: () => { setError(null); refresh(); },
    onError,
  });
  const remove = useMutation({
    mutationFn: (userId: string) => api(`/projects/${id}/members/${userId}`, { method: "DELETE" }),
    onSuccess: () => { setError(null); refresh(); },
    onError,
  });

  if (members.isLoading || !project) return <Spinner />;
  if (members.isError) return <ErrorState error={members.error} onRetry={() => members.refetch()} />;
  const manage = project.capabilities.can_manage_members;
  const present = new Set(members.data!.map((m) => m.user_id));
  const candidates = (people.data ?? []).filter((p) => !present.has(p.user_id));

  return (
    <Card>
      <CardHeader title={`Team (${members.data!.length})`} />
      <div className="space-y-4 p-5">
        <FormError message={error} />
        <ul className="divide-y divide-slate-100">
          {members.data!.map((m) => (
            <li key={m.user_id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
              <div>
                <p className="font-medium text-slate-900">
                  {m.display_name} {m.user_id === user?.id && <span className="text-xs text-slate-500">(you)</span>}
                </p>
                <p className="text-slate-500">{m.email}</p>
              </div>
              {manage ? (
                <div className="flex items-center gap-2">
                  <Select
                    aria-label={`Role for ${m.display_name}`}
                    value={m.roles[0]}
                    onChange={(e) => setRole.mutate({ user_id: m.user_id, role: e.target.value })}
                    className="w-48"
                  >
                    {PROJECT_ROLES.map((r) => (
                      <option key={r} value={r}>
                        {label(r)}
                      </option>
                    ))}
                  </Select>
                  <Button variant="ghost" onClick={() => remove.mutate(m.user_id)} loading={remove.isPending && remove.variables === m.user_id}>
                    Remove
                  </Button>
                </div>
              ) : (
                <span className="text-slate-700">{m.roles.map(label).join(", ")}</span>
              )}
            </li>
          ))}
        </ul>
        {manage && (
          <div className="flex flex-wrap items-end gap-2 border-t border-slate-200 pt-4">
            <div>
              <label htmlFor="new-user" className="mb-1 block text-xs font-medium text-slate-700">Add person</label>
              <Select id="new-user" value={newUser} onChange={(e) => setNewUser(e.target.value)} className="w-64">
                <option value="">{candidates.length ? "Choose…" : "Everyone is already a member"}</option>
                {candidates.map((p) => (
                  <option key={p.user_id} value={p.user_id}>
                    {p.display_name} ({p.email})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <label htmlFor="new-role" className="mb-1 block text-xs font-medium text-slate-700">Role</label>
              <Select id="new-role" value={newRole} onChange={(e) => setNewRole(e.target.value)} className="w-48">
                {PROJECT_ROLES.map((r) => (
                  <option key={r} value={r}>
                    {label(r)}
                  </option>
                ))}
              </Select>
            </div>
            <Button onClick={() => add.mutate()} disabled={!newUser} loading={add.isPending}>
              Add to project
            </Button>
          </div>
        )}
        {manage && <p className="text-xs text-slate-500">People must already belong to the organization. Admins invite new people under Settings.</p>}
      </div>
    </Card>
  );
}

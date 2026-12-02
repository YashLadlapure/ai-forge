"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { GithubSettings } from "@/components/GithubSettings";
import { Button, Card, CardHeader, ErrorState, Field, FormError, Input, PageHeader, Pagination, Select, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, label } from "@/lib/format";
import type { AiModel, AuditEntry, Invite, ModelVersion, OrgMember, Page, ProviderInfo, SessionUser } from "@/lib/types";

function Profile() {
  const { user, setUser } = useAuth();
  const [name, setName] = useState(user?.display_name ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: () => api<SessionUser>("/me", { method: "PATCH", body: { display_name: name } }),
    onSuccess: (u) => { setUser(u); setError(null); setSaved(true); },
    onError: (e) => { setSaved(false); setError(e.message); },
  });
  return (
    <Card>
      <CardHeader title="Your profile" />
      <form
        className="space-y-4 p-5"
        onSubmit={(e) => { e.preventDefault(); save.mutate(); }}
      >
        <FormError message={error} />
        {saved && <p role="status" className="rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-800">Saved.</p>}
        <Field label="Email" htmlFor="email">
          <Input id="email" value={user?.email ?? ""} disabled readOnly />
        </Field>
        <Field label="Display name" htmlFor="display_name">
          <Input id="display_name" value={name} onChange={(e) => setName(e.target.value)} minLength={1} maxLength={120} required />
        </Field>
        <p className="text-sm text-slate-600">
          {user?.org.name} · {label(user?.org.role ?? "")}
        </p>
        <Button type="submit" loading={save.isPending} disabled={!name.trim() || name === user?.display_name}>
          Save profile
        </Button>
      </form>
    </Card>
  );
}

function Members() {
  const qc = useQueryClient();
  const { user } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("org_member");
  const [invite, setInvite] = useState<Invite | null>(null);

  const q = useQuery({ queryKey: ["org-members"], queryFn: () => api<OrgMember[]>("/org/members") });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["org-members"] });
    qc.invalidateQueries({ queryKey: ["org-people"] });
    qc.invalidateQueries({ queryKey: ["audit"] });
  };
  const onError = (e: Error) => setError(e.message);

  const send = useMutation({
    mutationFn: () => api<Invite>("/org/invitations", { method: "POST", body: { email, org_role: role } }),
    onSuccess: (i) => { setError(null); setInvite(i); setEmail(""); refresh(); },
    onError,
  });
  const changeRole = useMutation({
    mutationFn: (v: { id: string; org_role: string }) =>
      api(`/org/members/${v.id}`, { method: "PATCH", body: { org_role: v.org_role } }),
    onSuccess: () => { setError(null); refresh(); },
    onError,
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/org/members/${id}`, { method: "DELETE" }),
    onSuccess: () => { setError(null); refresh(); },
    onError,
  });

  return (
    <Card>
      <CardHeader title="Organization members" />
      <div className="space-y-4 p-5">
        <FormError message={error} />
        {q.isLoading ? (
          <Spinner />
        ) : q.isError ? (
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        ) : (
          <ul className="divide-y divide-slate-100">
            {q.data!.map((m) => (
              <li key={m.user_id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
                <div>
                  <p className="font-medium text-slate-900">
                    {m.display_name} {m.user_id === user?.id && <span className="text-xs text-slate-500">(you)</span>}
                  </p>
                  <p className="text-slate-500">{m.email}</p>
                </div>
                <div className="flex items-center gap-2">
                  <Select
                    aria-label={`Organization role for ${m.display_name}`}
                    value={m.org_role}
                    onChange={(e) => changeRole.mutate({ id: m.user_id, org_role: e.target.value })}
                    className="w-40"
                  >
                    <option value="org_admin">Admin</option>
                    <option value="org_member">Member</option>
                  </Select>
                  <Button
                    variant="ghost"
                    onClick={() => remove.mutate(m.user_id)}
                    loading={remove.isPending && remove.variables === m.user_id}
                  >
                    Remove
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
        <form
          className="flex flex-wrap items-end gap-2 border-t border-white/60 pt-4"
          onSubmit={(e) => { e.preventDefault(); setInvite(null); send.mutate(); }}
        >
          <Field label="Invite by email" htmlFor="invite-email">
            <Input id="invite-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required className="w-72" />
          </Field>
          <Field label="Role" htmlFor="invite-role">
            <Select id="invite-role" value={role} onChange={(e) => setRole(e.target.value)} className="w-40">
              <option value="org_member">Member</option>
              <option value="org_admin">Admin</option>
            </Select>
          </Field>
          <Button type="submit" loading={send.isPending}>
            Create invitation
          </Button>
        </form>
        {invite && (
          <div role="status" className="rounded-md border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            <p className="font-medium">Invitation created for {invite.email}.</p>
            <p className="mt-1">
              Email delivery is not set up yet, so share this code with them yourself. It is shown only once and expires{" "}
              {formatDateTime(invite.expires_at)}.
            </p>
            <code className="mt-2 block break-all rounded-lg bg-white/80 px-2 py-1 font-mono text-xs">{invite.invite_token}</code>
          </div>
        )}
      </div>
    </Card>
  );
}

function AiModels({ isAdmin }: { isAdmin: boolean }) {
  const qc = useQueryClient();
  const models = useQuery({ queryKey: ["ai-models"], queryFn: () => api<AiModel[]>("/ai/models") });
  const providers = useQuery({ queryKey: ["ai-providers"], queryFn: () => api<ProviderInfo[]>("/ai/providers") });
  const [error, setError] = useState<string | null>(null);
  const [f, setF] = useState({ provider: "openai", model: "", label: "" });
  const refresh = () => { setError(null); qc.invalidateQueries({ queryKey: ["ai-models"] }); };
  const add = useMutation({
    mutationFn: () => api("/ai/models", { method: "POST", body: { ...f, label: f.label || f.model } }),
    onSuccess: () => { setF({ ...f, model: "", label: "" }); refresh(); },
    onError: (e) => setError(e.message),
  });
  const patch = useMutation({
    mutationFn: (v: { id: string; body: Record<string, unknown> }) => api(`/ai/models/${v.id}`, { method: "PATCH", body: v.body }),
    onSuccess: refresh,
    onError: (e) => setError(e.message),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/ai/models/${id}`, { method: "DELETE" }),
    onSuccess: refresh,
    onError: (e) => setError(e.message),
  });
  return (
    <Card>
      <CardHeader title="AI models" />
      <div className="space-y-4 p-5 text-sm">
        <FormError message={error} />
        <ul className="space-y-1 text-slate-700">
          {providers.data?.map((p) => (
            <li key={p.name}><span className="font-medium">{label(p.name)}</span>: {p.available ? "available" : "not available"} <span className="text-slate-500">— {p.detail}</span></li>
          ))}
        </ul>
        {models.isLoading ? <Spinner /> : models.data!.length === 0 ? <p className="text-slate-600">No models registered. Agents cannot run until one is added.</p> : (
          <ul className="divide-y divide-white/60">
            {models.data!.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span>{m.label} <span className="text-xs text-slate-500">{m.provider}/{m.model}{m.is_default && " · default"}{!m.enabled && " · disabled"}</span></span>
                {isAdmin && (
                  <span className="flex gap-1">
                    {!m.is_default && m.enabled && <Button variant="ghost" onClick={() => patch.mutate({ id: m.id, body: { is_default: true } })}>Make default</Button>}
                    <Button variant="ghost" onClick={() => patch.mutate({ id: m.id, body: { enabled: !m.enabled } })}>{m.enabled ? "Disable" : "Enable"}</Button>
                    <Button variant="ghost" onClick={() => remove.mutate(m.id)}>Remove</Button>
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
        {isAdmin && (
          <form className="flex flex-wrap items-end gap-2 border-t border-white/60 pt-4" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
            <Field label="Provider" htmlFor="ai-provider">
              <Select id="ai-provider" value={f.provider} onChange={(e) => setF({ ...f, provider: e.target.value })} className="w-36">
                {providers.data?.map((p) => <option key={p.name} value={p.name}>{label(p.name)}</option>)}
              </Select>
            </Field>
            <Field label="Model name" htmlFor="ai-model"><Input id="ai-model" required value={f.model} onChange={(e) => setF({ ...f, model: e.target.value })} placeholder="e.g. gpt-4o or llama3.1:8b" className="w-64" /></Field>
            <Field label="Label" htmlFor="ai-label"><Input id="ai-label" value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} className="w-48" /></Field>
            <Button type="submit" loading={add.isPending}>Register model</Button>
          </form>
        )}
      </div>
    </Card>
  );
}

function ModelVersions({ isAdmin }: { isAdmin: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["model-versions"], queryFn: () => api<ModelVersion[]>("/ai/model-versions") });
  const [error, setError] = useState<string | null>(null);
  const [f, setF] = useState({ name: "", version: "", base_model: "", license: "", artifact_uri: "" });
  const done = () => { setError(null); qc.invalidateQueries({ queryKey: ["model-versions"] }); };
  const add = useMutation({
    mutationFn: () => api("/ai/model-versions", { method: "POST", body: f }),
    onSuccess: () => { setF({ name: "", version: "", base_model: "", license: "", artifact_uri: "" }); done(); },
    onError: (e) => setError(e.message),
  });
  const setStatus = useMutation({
    mutationFn: (v: { id: string; status: string }) => api(`/ai/model-versions/${v.id}`, { method: "PATCH", body: { status: v.status } }),
    onSuccess: done,
    onError: (e) => setError(e.message),
  });
  return (
    <Card>
      <CardHeader title="Fine-tuned model versions" />
      <div className="space-y-4 p-5 text-sm">
        <FormError message={error} />
        <p className="text-slate-600">A record of each trained model: base model, license, where the weights live and its evaluation. A version needs recorded evaluation metrics before it can be a candidate or promoted.</p>
        {q.isLoading ? <Spinner /> : q.data!.length === 0 ? <p className="text-slate-600">No versions registered.</p> : (
          <ul className="divide-y divide-white/60">
            {q.data!.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span>{m.name} {m.version} <span className="text-xs text-slate-500">{m.base_model} · {m.license} · {m.status}{m.eval_metrics ? " · evaluated" : " · not evaluated"}</span></span>
                {isAdmin && m.status !== "retired" && (
                  <span className="flex gap-1">
                    {m.status === "registered" && <Button variant="ghost" onClick={() => setStatus.mutate({ id: m.id, status: "candidate" })}>Mark candidate</Button>}
                    {m.status === "candidate" && <Button variant="ghost" onClick={() => setStatus.mutate({ id: m.id, status: "promoted" })}>Promote</Button>}
                    <Button variant="ghost" onClick={() => setStatus.mutate({ id: m.id, status: "retired" })}>Retire</Button>
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
        {isAdmin && (
          <form className="flex flex-wrap items-end gap-2 border-t border-white/60 pt-4" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
            <Field label="Name" htmlFor="mv-name"><Input id="mv-name" required minLength={2} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} className="w-40" /></Field>
            <Field label="Version" htmlFor="mv-ver"><Input id="mv-ver" required value={f.version} onChange={(e) => setF({ ...f, version: e.target.value })} className="w-24" /></Field>
            <Field label="Base model" htmlFor="mv-base"><Input id="mv-base" required minLength={2} value={f.base_model} onChange={(e) => setF({ ...f, base_model: e.target.value })} className="w-56" /></Field>
            <Field label="License" htmlFor="mv-lic"><Input id="mv-lic" required minLength={2} value={f.license} onChange={(e) => setF({ ...f, license: e.target.value })} className="w-32" /></Field>
            <Field label="Artifact location" htmlFor="mv-uri"><Input id="mv-uri" value={f.artifact_uri} onChange={(e) => setF({ ...f, artifact_uri: e.target.value })} className="w-56" /></Field>
            <Button type="submit" loading={add.isPending}>Register version</Button>
          </form>
        )}
      </div>
    </Card>
  );
}

function Audit() {
  const [page, setPage] = useState(1);
  const q = useQuery({
    queryKey: ["audit", page],
    queryFn: () => api<Page<AuditEntry>>("/org/audit-logs", { query: { page, page_size: 20 } }),
    placeholderData: keepPreviousData,
  });
  return (
    <Card>
      <CardHeader title="Audit log" />
      {q.isLoading ? (
        <Spinner />
      ) : q.isError ? (
        <ErrorState error={q.error} onRetry={() => q.refetch()} />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-white/60 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-5 py-2">When</th>
                <th className="px-5 py-2">Who</th>
                <th className="px-5 py-2">Action</th>
                <th className="px-5 py-2">Target</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {q.data!.items.map((a) => (
                <tr key={a.id}>
                  <td className="whitespace-nowrap px-5 py-2 text-slate-600">{formatDateTime(a.created_at)}</td>
                  <td className="px-5 py-2">{a.actor_name ?? "System"}</td>
                  <td className="px-5 py-2 font-mono text-xs">{a.action}</td>
                  <td className="px-5 py-2 text-slate-600">{label(a.entity_type)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {q.data && <Pagination page={q.data.page} pageSize={q.data.page_size} total={q.data.total} onPage={setPage} />}
    </Card>
  );
}

export default function SettingsPage() {
  const { user } = useAuth();
  const isAdmin = user?.org.role === "org_admin";
  return (
    <>
      <PageHeader title="Settings" />
      <div className="space-y-6">
        <Profile />
        <AiModels isAdmin={isAdmin} />
        <ModelVersions isAdmin={isAdmin} />
        {isAdmin ? (
          <>
            <GithubSettings />
            <Members />
            <Audit />
          </>
        ) : (
          <p className="text-sm text-slate-600">Only organization admins can manage members and view the audit log.</p>
        )}
      </div>
    </>
  );
}

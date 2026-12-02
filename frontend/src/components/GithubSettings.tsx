"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card, CardHeader, ConfirmDialog, Field, FormError, Input, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { GithubConn } from "@/lib/types";

export function GithubSettings() {
  const qc = useQueryClient();
  const conn = useQuery({ queryKey: ["github"], queryFn: () => api<GithubConn>("/integrations/github") });
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const save = useMutation({
    mutationFn: () => api<GithubConn>("/integrations/github", { method: "PUT", body: { token } }),
    onSuccess: () => { setToken(""); setError(null); qc.invalidateQueries({ queryKey: ["github"] }); },
    onError: (e) => setError(e.message),
  });
  const remove = useMutation({
    mutationFn: () => api("/integrations/github", { method: "DELETE" }),
    onSuccess: () => { setConfirm(false); qc.invalidateQueries({ queryKey: ["github"] }); },
    onError: (e) => { setConfirm(false); setError(e.message); },
  });
  return (
    <Card>
      <CardHeader title="GitHub" />
      <div className="space-y-3 p-5 text-sm">
        <FormError message={error} />
        {conn.isLoading ? <Spinner /> : conn.data?.connected ? (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>Connected as <strong>{conn.data.account_login}</strong>{conn.data.connected_at && ` since ${formatDateTime(conn.data.connected_at)}`}.</span>
            <Button variant="secondary" onClick={() => setConfirm(true)}>Disconnect</Button>
          </div>
        ) : <p className="text-slate-600">Not connected.</p>}
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <Field label={conn.data?.connected ? "Replace token" : "Personal access token (read-only)"} htmlFor="ghtoken">
            <Input id="ghtoken" type="password" autoComplete="off" required value={token} onChange={(e) => setToken(e.target.value)} className="w-80" />
          </Field>
          <Button type="submit" loading={save.isPending}>Save</Button>
        </form>
        <p className="text-xs text-slate-600">Use a fine-grained token with read-only access to the repositories you want to link. It is stored encrypted and never shown again. The platform only reads from GitHub.</p>
      </div>
      <ConfirmDialog open={confirm} title="Disconnect GitHub" message="Repository links stay, but pull request details stop refreshing from GitHub." confirmLabel="Disconnect" onConfirm={() => remove.mutate()} onCancel={() => setConfirm(false)} />
    </Card>
  );
}

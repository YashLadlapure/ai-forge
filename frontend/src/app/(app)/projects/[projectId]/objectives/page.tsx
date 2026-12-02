"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button, Card, ConfirmDialog, Field, FormError, Input, Select, Spinner, Textarea } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useProject, useProjectId } from "@/lib/hooks";
import type { Project } from "@/lib/types";
import { useRouter } from "next/navigation";

const schema = z.object({
  name: z.string().min(2, "Enter a project name").max(200),
  description: z.string().max(5000),
  objectives: z.string().max(20000),
  scope: z.string().max(20000),
  status: z.enum(["planning", "active", "on_hold", "completed"]),
  health: z.enum(["unknown", "on_track", "at_risk", "off_track"]),
  start_date: z.string(),
  target_date: z.string(),
});
type Values = z.infer<typeof schema>;

export default function ObjectivesPage() {
  const id = useProjectId();
  const router = useRouter();
  const qc = useQueryClient();
  const { data: p } = useProject();
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const form = useForm<Values>({ resolver: zodResolver(schema) });
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isDirty },
  } = form;

  useEffect(() => {
    if (p)
      reset({
        name: p.name,
        description: p.description,
        objectives: p.objectives,
        scope: p.scope,
        status: p.status === "archived" ? "planning" : p.status,
        health: p.health,
        start_date: p.start_date ?? "",
        target_date: p.target_date ?? "",
      });
  }, [p, reset]);

  const save = useMutation({
    mutationFn: (v: Values) =>
      api<Project>(`/projects/${id}`, {
        method: "PATCH",
        body: { ...v, start_date: v.start_date || null, target_date: v.target_date || null, row_version: p!.row_version },
      }),
    onSuccess: (updated) => {
      qc.setQueryData(["project", id], updated);
      qc.invalidateQueries({ queryKey: ["projects"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      qc.invalidateQueries({ queryKey: ["activity", id] });
      setSaved(true);
    },
    onError: (e) => {
      setSaved(false);
      setError(
        e instanceof ApiError && e.code === "stale_version"
          ? "Someone else changed this project. Reload the page to see their changes, then re-apply yours."
          : e.message,
      );
    },
  });

  const archive = useMutation({
    mutationFn: () => api(`/projects/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      router.replace("/projects");
    },
    onError: (e) => {
      setConfirmArchive(false);
      setError(e.message);
    },
  });

  if (!p) return <Spinner />;
  const canEdit = p.capabilities.can_edit;

  return (
    <form onSubmit={handleSubmit((v) => { setError(null); setSaved(false); save.mutate(v); })} noValidate>
      <Card className="space-y-5 p-5">
        {!canEdit && <p className="rounded-md bg-slate-100 px-3 py-2 text-sm text-slate-700">You can view this project but only a project manager can edit it.</p>}
        <FormError message={error} />
        {saved && <p role="status" className="rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-800">Saved.</p>}
        <fieldset disabled={!canEdit} className="space-y-5">
          <Field label="Project name" htmlFor="name" error={errors.name?.message}>
            <Input id="name" {...register("name")} />
          </Field>
          <Field label="Description" htmlFor="description" error={errors.description?.message}>
            <Textarea id="description" {...register("description")} />
          </Field>
          <Field label="Objectives" htmlFor="objectives" error={errors.objectives?.message}>
            <Textarea id="objectives" rows={6} {...register("objectives")} />
          </Field>
          <Field label="Scope" htmlFor="scope" error={errors.scope?.message}>
            <Textarea id="scope" rows={6} {...register("scope")} />
          </Field>
          <div className="grid gap-4 sm:grid-cols-4">
            <Field label="Status" htmlFor="status">
              <Select id="status" {...register("status")}>
                <option value="planning">Planning</option>
                <option value="active">Active</option>
                <option value="on_hold">On hold</option>
                <option value="completed">Completed</option>
              </Select>
            </Field>
            <Field label="Health" htmlFor="health">
              <Select id="health" {...register("health")}>
                <option value="unknown">Not assessed</option>
                <option value="on_track">On track</option>
                <option value="at_risk">At risk</option>
                <option value="off_track">Off track</option>
              </Select>
            </Field>
            <Field label="Start date" htmlFor="start_date">
              <Input id="start_date" type="date" {...register("start_date")} />
            </Field>
            <Field label="Target date" htmlFor="target_date">
              <Input id="target_date" type="date" {...register("target_date")} />
            </Field>
          </div>
        </fieldset>
        {canEdit && (
          <div className="flex justify-between border-t border-slate-200 pt-4">
            <Button type="button" variant="danger" onClick={() => setConfirmArchive(true)}>
              Archive project
            </Button>
            <Button type="submit" loading={save.isPending} disabled={!isDirty}>
              Save changes
            </Button>
          </div>
        )}
      </Card>
      <ConfirmDialog
        open={confirmArchive}
        title="Archive this project?"
        message="The project disappears from lists and the dashboard. This keeps its history but cannot be undone from the app yet."
        confirmLabel="Archive"
        loading={archive.isPending}
        onConfirm={() => archive.mutate()}
        onCancel={() => setConfirmArchive(false)}
      />
    </form>
  );
}

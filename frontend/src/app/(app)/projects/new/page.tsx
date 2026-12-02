"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { Button, Card, Field, FormError, Input, PageHeader, Select, Spinner, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { label } from "@/lib/format";
import { PROJECT_ROLES, type Methodology, type Project, type ProjectMember } from "@/lib/types";

const schema = z
  .object({
    name: z.string().min(2, "Enter a project name").max(200),
    key: z
      .string()
      .transform((v) => v.trim().toUpperCase())
      .pipe(z.string().regex(/^[A-Z][A-Z0-9]{1,9}$/, "2-10 letters or digits, starting with a letter")),
    description: z.string().max(5000),
    objectives: z.string().max(20000),
    scope: z.string().max(20000),
    methodology: z.string().min(1, "Choose a methodology"),
    start_date: z.string(),
    target_date: z.string(),
  })
  .refine((v) => !v.start_date || !v.target_date || v.target_date >= v.start_date, {
    path: ["target_date"],
    message: "Target date cannot be before the start date",
  });
type Input_ = z.input<typeof schema>;
type Output_ = z.output<typeof schema>;

export default function NewProjectPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [members, setMembers] = useState<{ user_id: string; role: string }[]>([]);
  const methods = useQuery({ queryKey: ["methodologies"], queryFn: () => api<Methodology[]>("/methodologies"), staleTime: Infinity });
  const people = useQuery({ queryKey: ["org-people"], queryFn: () => api<ProjectMember[]>("/org/people") });
  const {
    register,
    handleSubmit,
    control,
    formState: { errors },
  } = useForm<Input_, unknown, Output_>({
    resolver: zodResolver(schema),
    defaultValues: { name: "", key: "", description: "", objectives: "", scope: "", methodology: "", start_date: "", target_date: "" },
  });
  const chosen = useWatch({ control, name: "methodology" });

  const create = useMutation({
    mutationFn: (v: Output_) =>
      api<Project>("/projects", {
        method: "POST",
        body: {
          ...v,
          start_date: v.start_date || null,
          target_date: v.target_date || null,
          members: members.map((m) => ({ user_id: m.user_id, roles: [m.role] })),
        },
      }),
    onSuccess: (p) => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      router.push(`/projects/${p.id}`);
    },
    onError: (e) => setError(e.message),
  });

  if (methods.isLoading || people.isLoading) return <Spinner />;
  const me = people.data ?? [];

  return (
    <>
      <PageHeader title="New project" description="You become the project manager. Add teammates now or later." />
      <form onSubmit={handleSubmit((v) => { setError(null); create.mutate(v); })} noValidate>
        <Card className="space-y-5 p-5">
          <FormError message={error} />
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <Field label="Project name" htmlFor="name" error={errors.name?.message}>
                <Input id="name" {...register("name")} />
              </Field>
            </div>
            <Field label="Key" htmlFor="key" error={errors.key?.message} hint="Short unique code, e.g. BOOK">
              <Input id="key" className="uppercase" {...register("key")} />
            </Field>
          </div>
          <Field label="Description" htmlFor="description" error={errors.description?.message}>
            <Textarea id="description" {...register("description")} />
          </Field>
          <Field label="Objectives" htmlFor="objectives" error={errors.objectives?.message}>
            <Textarea id="objectives" {...register("objectives")} />
          </Field>
          <Field label="Scope" htmlFor="scope" error={errors.scope?.message}>
            <Textarea id="scope" {...register("scope")} />
          </Field>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Methodology" htmlFor="methodology" error={errors.methodology?.message}>
              <Select id="methodology" {...register("methodology")}>
                <option value="">Choose…</option>
                {methods.data?.map((m) => (
                  <option key={m.key} value={m.key}>
                    {m.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Start date" htmlFor="start_date">
              <Input id="start_date" type="date" {...register("start_date")} />
            </Field>
            <Field label="Target date" htmlFor="target_date" error={errors.target_date?.message}>
              <Input id="target_date" type="date" {...register("target_date")} />
            </Field>
          </div>
          {chosen && <p className="text-sm text-slate-600">{methods.data?.find((m) => m.key === chosen)?.description}</p>}

          <fieldset className="space-y-3">
            <legend className="text-sm font-medium text-slate-800">Team</legend>
            {members.map((m, i) => (
              <div key={i} className="flex flex-wrap items-center gap-2">
                <Select aria-label="Person" value={m.user_id} onChange={(e) => setMembers(members.map((x, j) => (j === i ? { ...x, user_id: e.target.value } : x)))} className="w-60">
                  {me.map((p) => (
                    <option key={p.user_id} value={p.user_id}>
                      {p.display_name} ({p.email})
                    </option>
                  ))}
                </Select>
                <Select aria-label="Role" value={m.role} onChange={(e) => setMembers(members.map((x, j) => (j === i ? { ...x, role: e.target.value } : x)))} className="w-48">
                  {PROJECT_ROLES.map((r) => (
                    <option key={r} value={r}>
                      {label(r)}
                    </option>
                  ))}
                </Select>
                <Button type="button" variant="ghost" onClick={() => setMembers(members.filter((_, j) => j !== i))}>
                  Remove
                </Button>
              </div>
            ))}
            <Button
              type="button"
              variant="secondary"
              disabled={me.length === 0}
              onClick={() => setMembers([...members, { user_id: me[0].user_id, role: "developer" }])}
            >
              Add team member
            </Button>
          </fieldset>

          <div className="flex justify-end gap-2 border-t border-slate-200 pt-4">
            <Button type="button" variant="secondary" onClick={() => router.push("/projects")}>
              Cancel
            </Button>
            <Button type="submit" loading={create.isPending}>
              Create project
            </Button>
          </div>
        </Card>
      </form>
    </>
  );
}

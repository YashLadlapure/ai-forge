"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { Button, Field, FormError, Input } from "@/components/ui";
import { useAuth } from "@/lib/auth";

const schema = z
  .object({
    display_name: z.string().min(1, "Enter your name").max(120),
    email: z.string().email("Enter a valid email address"),
    password: z.string().min(12, "Use at least 12 characters").max(128),
    mode: z.enum(["create", "join"]),
    organization_name: z.string().optional(),
    invite_token: z.string().optional(),
  })
  .superRefine((v, ctx) => {
    if (v.mode === "create" && (v.organization_name?.trim().length ?? 0) < 2)
      ctx.addIssue({ code: "custom", path: ["organization_name"], message: "Enter an organization name" });
    if (v.mode === "join" && !v.invite_token?.trim())
      ctx.addIssue({ code: "custom", path: ["invite_token"], message: "Paste the invitation code you were given" });
  });
type Values = z.infer<typeof schema>;

export default function RegisterPage() {
  const { register: signUp } = useAuth();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    control,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { mode: "create" } });
  const mode = useWatch({ control, name: "mode" });

  async function onSubmit(v: Values) {
    setError(null);
    try {
      await signUp({
        email: v.email,
        password: v.password,
        display_name: v.display_name,
        ...(v.mode === "create"
          ? { organization_name: v.organization_name?.trim() }
          : { invite_token: v.invite_token?.trim() }),
      });
      router.replace("/dashboard");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Registration failed");
    }
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
      <h1 className="text-lg font-semibold">Create your account</h1>
      <FormError message={error} />
      <fieldset className="flex gap-4 text-sm">
        <legend className="sr-only">Registration type</legend>
        <label className="flex items-center gap-2">
          <input type="radio" value="create" {...register("mode")} /> New organization
        </label>
        <label className="flex items-center gap-2">
          <input type="radio" value="join" {...register("mode")} /> I have an invitation
        </label>
      </fieldset>
      <Field label="Your name" htmlFor="display_name" error={errors.display_name?.message}>
        <Input id="display_name" autoComplete="name" {...register("display_name")} />
      </Field>
      <Field label="Email" htmlFor="email" error={errors.email?.message}>
        <Input id="email" type="email" autoComplete="email" {...register("email")} />
      </Field>
      <Field label="Password" htmlFor="password" error={errors.password?.message} hint="At least 12 characters.">
        <Input id="password" type="password" autoComplete="new-password" {...register("password")} />
      </Field>
      {mode === "create" ? (
        <Field label="Organization name" htmlFor="organization_name" error={errors.organization_name?.message}>
          <Input id="organization_name" {...register("organization_name")} />
        </Field>
      ) : (
        <Field
          label="Invitation code"
          htmlFor="invite_token"
          error={errors.invite_token?.message}
          hint="Use the same email address the invitation was sent to."
        >
          <Input id="invite_token" autoComplete="off" {...register("invite_token")} />
        </Field>
      )}
      <Button type="submit" className="w-full" loading={isSubmitting}>
        Create account
      </Button>
      <p className="text-center text-sm">
        Already registered?{" "}
        <Link href="/login" className="text-indigo-700 hover:underline">
          Sign in
        </Link>
      </p>
    </form>
  );
}

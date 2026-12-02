"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button, Field, FormError, Input } from "@/components/ui";
import { api } from "@/lib/api";

const schema = z.object({
  token: z.string().min(1, "Paste your reset token"),
  new_password: z.string().min(12, "Use at least 12 characters").max(128),
});
type Values = z.infer<typeof schema>;

export default function ResetPasswordPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema) });

  async function onSubmit(v: Values) {
    setError(null);
    try {
      await api("/auth/reset-password", { method: "POST", body: v, auth: false });
      router.replace("/login");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Reset failed");
    }
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
      <h1 className="text-lg font-semibold">Choose a new password</h1>
      <FormError message={error} />
      <Field label="Reset token" htmlFor="token" error={errors.token?.message}>
        <Input id="token" autoComplete="off" {...register("token")} />
      </Field>
      <Field label="New password" htmlFor="new_password" error={errors.new_password?.message}>
        <Input id="new_password" type="password" autoComplete="new-password" {...register("new_password")} />
      </Field>
      <Button type="submit" className="w-full" loading={isSubmitting}>
        Set password
      </Button>
      <Link href="/login" className="block text-center text-sm text-indigo-700 hover:underline">
        Back to sign in
      </Link>
    </form>
  );
}

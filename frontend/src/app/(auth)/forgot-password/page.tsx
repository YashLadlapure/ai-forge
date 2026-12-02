"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button, Field, FormError, Input } from "@/components/ui";
import { api } from "@/lib/api";

const schema = z.object({ email: z.string().email("Enter a valid email address") });
type Values = z.infer<typeof schema>;

export default function ForgotPasswordPage() {
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema) });

  async function onSubmit(v: Values) {
    setError(null);
    try {
      await api("/auth/forgot-password", { method: "POST", body: v, auth: false });
      setDone(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    }
  }

  if (done)
    return (
      <div className="space-y-3 text-sm">
        <h1 className="text-lg font-semibold">Check your request</h1>
        <p>
          If an account exists for that email, a reset link has been issued. Email delivery is not configured yet,
          so ask your administrator or check the server log in development.
        </p>
        <Link href="/reset-password" className="text-indigo-700 hover:underline">
          I have a reset token
        </Link>
      </div>
    );

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
      <h1 className="text-lg font-semibold">Reset your password</h1>
      <FormError message={error} />
      <Field label="Email" htmlFor="email" error={errors.email?.message}>
        <Input id="email" type="email" autoComplete="email" {...register("email")} />
      </Field>
      <Button type="submit" className="w-full" loading={isSubmitting}>
        Request reset
      </Button>
      <Link href="/login" className="block text-center text-sm text-indigo-700 hover:underline">
        Back to sign in
      </Link>
    </form>
  );
}

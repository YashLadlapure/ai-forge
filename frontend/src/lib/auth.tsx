"use client";

import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, refreshSession, setAccessToken } from "./api";
import type { SessionUser, TokenResponse } from "./types";

type Status = "loading" | "authed" | "anon";

interface AuthValue {
  status: Status;
  user: SessionUser | null;
  login: (email: string, password: string) => Promise<void>;
  register: (input: {
    email: string;
    password: string;
    display_name: string;
    organization_name?: string;
    invite_token?: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  setUser: (u: SessionUser) => void;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUserState] = useState<SessionUser | null>(null);
  const queryClient = useQueryClient();

  const apply = useCallback((t: TokenResponse) => {
    setAccessToken(t.access_token);
    setUserState(t.user);
    setStatus("authed");
  }, []);

  useEffect(() => {
    let cancelled = false;
    refreshSession().then((t) => {
      if (cancelled) return;
      if (t) apply(t);
      else setStatus("anon");
    });
    return () => {
      cancelled = true;
    };
  }, [apply]);

  const value = useMemo<AuthValue>(
    () => ({
      status,
      user,
      setUser: setUserState,
      async login(email, password) {
        queryClient.clear();
        apply(await api<TokenResponse>("/auth/login", { method: "POST", body: { email, password }, auth: false }));
      },
      async register(input) {
        queryClient.clear();
        apply(await api<TokenResponse>("/auth/register", { method: "POST", body: input, auth: false }));
      },
      async logout() {
        try {
          await api("/auth/logout", { method: "POST", auth: false });
        } finally {
          setAccessToken(null);
          setUserState(null);
          setStatus("anon");
          queryClient.clear();
        }
      },
    }),
    [status, user, apply, queryClient],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

"use client";

import { useQuery } from "@tanstack/react-query";
import { BarChart3, Bell, CheckSquare, FolderKanban, LayoutDashboard, LogOut, Menu, Settings, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Dashboard } from "@/lib/types";
import { cx } from "./ui";

// Only screens that exist are listed. AI Agents, Analytics, My Tasks and Team
// are added in the phases that build them.
const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/projects", label: "Projects", icon: FolderKanban },
  { href: "/approvals", label: "Approvals", icon: CheckSquare },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/notifications", label: "Notifications", icon: Bell },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);

  const { data } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Dashboard>("/dashboard"),
    refetchInterval: 60_000,
  });
  const unread = data?.unread_notifications ?? 0;

  async function signOut() {
    await logout();
    router.replace("/login");
  }

  const nav = (
    <nav aria-label="Main" className="flex flex-col gap-1 p-3">
      {NAV.map(({ href, label, icon: Icon }) => {
        const active = pathname === href || pathname.startsWith(`${href}/`);
        return (
          <Link
            key={href}
            href={href}
            onClick={() => setOpen(false)}
            aria-current={active ? "page" : undefined}
            className={cx(
              "flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium",
              active ? "bg-white/80 text-indigo-700 shadow-sm" : "text-slate-700 hover:bg-white/50",
            )}
          >
            <Icon className="size-4" aria-hidden />
            <span className="flex-1">{label}</span>
            {href === "/notifications" && unread > 0 && (
              <span className="rounded-full bg-indigo-600 px-2 py-0.5 text-xs text-white">{unread}</span>
            )}
          </Link>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 glass-strong px-4">
        <button
          className="rounded-md p-2 text-slate-700 hover:bg-white/60 md:hidden"
          aria-label={open ? "Close menu" : "Open menu"}
          onClick={() => setOpen((v) => !v)}
        >
          {open ? <X className="size-5" /> : <Menu className="size-5" />}
        </button>
        <Link href="/dashboard" className="text-base font-semibold text-slate-900">
          AI-FORGE
        </Link>
        <span className="hidden text-sm text-slate-500 sm:inline">{user?.org.name}</span>
        <div className="ml-auto flex items-center gap-3">
          <span className="hidden text-sm text-slate-700 sm:inline">{user?.display_name}</span>
          <button
            onClick={signOut}
            className="flex items-center gap-2 rounded-full px-3 py-1.5 text-sm text-slate-700 hover:bg-white/60"
          >
            <LogOut className="size-4" aria-hidden /> Sign out
          </button>
        </div>
      </header>
      <div className="flex">
        <aside className="glass m-3 mr-0 hidden w-56 shrink-0 self-start rounded-2xl md:sticky md:top-[4.25rem] md:block">{nav}</aside>
        {open && <aside className="fixed inset-x-0 top-14 z-20 glass-strong mx-3 mt-2 rounded-2xl md:hidden">{nav}</aside>}
        <main className="min-w-0 flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}

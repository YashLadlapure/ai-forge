"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ErrorState, HealthBadge, Spinner, StatusBadge, cx } from "@/components/ui";
import { methodologyLabel } from "@/lib/format";
import { useProject, useProjectId } from "@/lib/hooks";

const TABS = [
  { href: "", label: "Overview" },
  { href: "/backlog", label: "Backlog" },
  { href: "/board", label: "Board" },
  { href: "/sprints", label: "Sprints & Milestones" },
  { href: "/requirements", label: "Requirements" },
  { href: "/workflow", label: "Workflow" },
  { href: "/artifacts", label: "Artifacts" },
  { href: "/agents", label: "AI Agents" },
  { href: "/memory", label: "Project Memory" },
  { href: "/engineering", label: "Engineering" },
  { href: "/quality", label: "Quality" },
  { href: "/security", label: "Security" },
  { href: "/code", label: "Code" },
  { href: "/deployments", label: "Deployments" },
  { href: "/analytics", label: "Analytics" },
  { href: "/objectives", label: "Objectives & Scope" },
  { href: "/members", label: "Members" },
  { href: "/activity", label: "Activity" },
];

export default function ProjectLayout({ children }: { children: React.ReactNode }) {
  const id = useProjectId();
  const pathname = usePathname();
  const q = useProject();

  if (q.isLoading) return <Spinner />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const p = q.data!;
  const base = `/projects/${id}`;

  return (
    <>
      <div className="mb-4">
        <Link href="/projects" className="text-sm text-slate-500 hover:underline">
          Projects
        </Link>
        <div className="mt-1 flex flex-wrap items-center gap-3">
          <h1 className="text-xl font-semibold text-slate-900">{p.name}</h1>
          <span className="text-sm text-slate-500">{p.key}</span>
          <StatusBadge status={p.status} />
          <HealthBadge health={p.health} />
          <span className="text-sm text-slate-600">{methodologyLabel[p.methodology] ?? p.methodology}</span>
        </div>
      </div>
      <nav aria-label="Project sections" className="mb-6 flex gap-1 overflow-x-auto border-b border-white/60">
        {TABS.map((t) => {
          const href = base + t.href;
          const active = t.href === "" ? pathname === base : pathname.startsWith(href);
          return (
            <Link
              key={t.label}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cx(
                "whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium",
                active ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-600 hover:text-slate-900",
              )}
            >
              {t.label}
            </Link>
          );
        })}
      </nav>
      {children}
    </>
  );
}

"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Button, Card, EmptyState, ErrorState, HealthBadge, Input, PageHeader, Pagination, Select, Spinner, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate, methodologyLabel } from "@/lib/format";
import type { Methodology, Page, Project } from "@/lib/types";

function ProjectList() {
  const params = useSearchParams();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState(params.get("status") ?? "");
  const [health, setHealth] = useState("");
  const [methodology, setMethodology] = useState("");
  const [sort, setSort] = useState("-updated_at");
  const [page, setPage] = useState(1);

  const methods = useQuery({ queryKey: ["methodologies"], queryFn: () => api<Methodology[]>("/methodologies"), staleTime: Infinity });
  const q = useQuery({
    queryKey: ["projects", { search, status, health, methodology, sort, page }],
    queryFn: () => api<Page<Project>>("/projects", { query: { q: search, status, health, methodology, sort, page, page_size: 10 } }),
    placeholderData: keepPreviousData,
  });

  const reset = <T,>(set: (v: T) => void) => (v: T) => {
    set(v);
    setPage(1);
  };

  return (
    <>
      <PageHeader
        title="Projects"
        description="Projects you are a member of."
        action={
          <Link href="/projects/new">
            <Button>New project</Button>
          </Link>
        }
      />
      <Card>
        <div className="grid gap-3 border-b border-slate-200 p-4 sm:grid-cols-2 lg:grid-cols-5">
          <Input aria-label="Search projects" placeholder="Search name or key" value={search} onChange={(e) => reset(setSearch)(e.target.value)} />
          <Select aria-label="Status" value={status} onChange={(e) => reset(setStatus)(e.target.value)}>
            <option value="">All statuses</option>
            {["planning", "active", "on_hold", "completed", "archived"].map((s) => (
              <option key={s} value={s}>
                {s.replace("_", " ")}
              </option>
            ))}
          </Select>
          <Select aria-label="Health" value={health} onChange={(e) => reset(setHealth)(e.target.value)}>
            <option value="">All health</option>
            <option value="on_track">On track</option>
            <option value="at_risk">At risk</option>
            <option value="off_track">Off track</option>
            <option value="unknown">Not assessed</option>
          </Select>
          <Select aria-label="Methodology" value={methodology} onChange={(e) => reset(setMethodology)(e.target.value)}>
            <option value="">All methodologies</option>
            {methods.data?.map((m) => (
              <option key={m.key} value={m.key}>
                {m.name}
              </option>
            ))}
          </Select>
          <Select aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="-updated_at">Recently updated</option>
            <option value="name">Name A-Z</option>
            <option value="-name">Name Z-A</option>
            <option value="target_date">Target date (earliest)</option>
            <option value="-created_at">Newest</option>
          </Select>
        </div>

        {q.isLoading ? (
          <Spinner />
        ) : q.isError ? (
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        ) : q.data!.items.length === 0 ? (
          <EmptyState
            title="No projects found"
            description={search || status || health || methodology ? "Try changing the filters." : "Create a project to get started."}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-2 font-medium">Project</th>
                  <th className="px-3 py-2 font-medium">Methodology</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 font-medium">Health</th>
                  <th className="px-3 py-2 font-medium">Members</th>
                  <th className="px-3 py-2 font-medium">Target</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {q.data!.items.map((p) => (
                  <tr key={p.id}>
                    <td className="px-5 py-2.5">
                      <Link href={`/projects/${p.id}`} className="font-medium text-indigo-700 hover:underline">
                        {p.name}
                      </Link>
                      <span className="ml-2 text-xs text-slate-500">{p.key}</span>
                    </td>
                    <td className="px-3 py-2.5">{methodologyLabel[p.methodology] ?? p.methodology}</td>
                    <td className="px-3 py-2.5">
                      <StatusBadge status={p.status} />
                    </td>
                    <td className="px-3 py-2.5">
                      <HealthBadge health={p.health} />
                    </td>
                    <td className="px-3 py-2.5">{p.member_count}</td>
                    <td className={`px-3 py-2.5 ${p.is_delayed ? "font-medium text-red-700" : ""}`}>{formatDate(p.target_date)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {q.data && <Pagination page={q.data.page} pageSize={q.data.page_size} total={q.data.total} onPage={setPage} />}
      </Card>
    </>
  );
}

export default function ProjectsPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <ProjectList />
    </Suspense>
  );
}

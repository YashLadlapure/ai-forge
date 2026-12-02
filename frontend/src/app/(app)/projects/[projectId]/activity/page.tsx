"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Card, EmptyState, ErrorState, Pagination, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useProjectId } from "@/lib/hooks";
import type { Activity, Page } from "@/lib/types";

export default function ActivityPage() {
  const id = useProjectId();
  const [page, setPage] = useState(1);
  const q = useQuery({
    queryKey: ["activity", id, page],
    queryFn: () => api<Page<Activity>>(`/projects/${id}/activity`, { query: { page, page_size: 20 } }),
    placeholderData: keepPreviousData,
  });

  return (
    <Card>
      {q.isLoading ? (
        <Spinner />
      ) : q.isError ? (
        <ErrorState error={q.error} onRetry={() => q.refetch()} />
      ) : q.data!.items.length === 0 ? (
        <EmptyState title="No activity yet" />
      ) : (
        <ul className="divide-y divide-slate-100">
          {q.data!.items.map((a) => (
            <li key={a.id} className="flex items-start justify-between gap-4 px-5 py-3 text-sm">
              <span>{a.summary}</span>
              <time className="shrink-0 text-xs text-slate-500">{formatDateTime(a.created_at)}</time>
            </li>
          ))}
        </ul>
      )}
      {q.data && <Pagination page={q.data.page} pageSize={q.data.page_size} total={q.data.total} onPage={setPage} />}
    </Card>
  );
}

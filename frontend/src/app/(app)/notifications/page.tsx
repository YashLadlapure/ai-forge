"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card, EmptyState, ErrorState, PageHeader, Pagination, Spinner, cx } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Notification, Page } from "@/lib/types";

export default function NotificationsPage() {
  const qc = useQueryClient();
  const [page, setPage] = useState(1);
  const [unreadOnly, setUnreadOnly] = useState(false);

  const q = useQuery({
    queryKey: ["notifications", page, unreadOnly],
    queryFn: () =>
      api<Page<Notification>>("/notifications", { query: { page, page_size: 20, unread_only: unreadOnly || undefined } }),
    placeholderData: keepPreviousData,
  });

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["notifications"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };
  const markRead = useMutation({
    mutationFn: (id: string) => api(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: refresh,
  });
  const markAll = useMutation({
    mutationFn: () => api("/notifications/read-all", { method: "POST" }),
    onSuccess: refresh,
  });

  return (
    <>
      <PageHeader
        title="Notifications"
        action={
          <Button variant="secondary" onClick={() => markAll.mutate()} loading={markAll.isPending}>
            Mark all as read
          </Button>
        }
      />
      <label className="mb-4 flex items-center gap-2 text-sm text-slate-700">
        <input
          type="checkbox"
          checked={unreadOnly}
          onChange={(e) => {
            setUnreadOnly(e.target.checked);
            setPage(1);
          }}
        />
        Unread only
      </label>
      <Card>
        {q.isLoading ? (
          <Spinner />
        ) : q.isError ? (
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        ) : q.data!.items.length === 0 ? (
          <EmptyState title={unreadOnly ? "No unread notifications" : "No notifications yet"} />
        ) : (
          <ul className="divide-y divide-slate-100">
            {q.data!.items.map((n) => (
              <li key={n.id} className="flex items-start justify-between gap-4 px-5 py-3 text-sm">
                <div>
                  <p className={cx("text-slate-900", !n.read && "font-semibold")}>{n.title}</p>
                  {n.body && <p className="text-slate-600">{n.body}</p>}
                  <time className="text-xs text-slate-500">{formatDateTime(n.created_at)}</time>
                </div>
                {!n.read && (
                  <Button variant="ghost" onClick={() => markRead.mutate(n.id)}>
                    Mark read
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
        {q.data && <Pagination page={q.data.page} pageSize={q.data.page_size} total={q.data.total} onPage={setPage} />}
      </Card>
    </>
  );
}

"use client";

import { useQuery } from "@tanstack/react-query";
import { Badge, Card, CardHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import type { PredictionT } from "@/lib/types";

const TITLES = { effort: "Estimated effort", defect: "Bug risk", late: "Late-delivery risk" } as const;

export function Predictions({ projectId, itemId }: { projectId: string; itemId: string }) {
  const q = useQuery({
    queryKey: ["predictions", projectId, itemId],
    queryFn: () => api<{ predictions: PredictionT[]; method: string }>(`/projects/${projectId}/work-items/${itemId}/predictions`),
  });
  return (
    <Card>
      <CardHeader title="Predictions from past work" />
      <div className="space-y-3 p-5 text-sm">
        {q.isLoading && <Spinner />}
        {q.isError && <p className="text-slate-600">Predictions are unavailable.</p>}
        {q.data?.predictions.map((p) => (
          <div key={p.kind}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium">{TITLES[p.kind]}</span>
              {p.available && <Badge color={p.reliable ? "green" : "amber"}>{p.reliable ? "beats baseline" : "unproven"}</Badge>}
            </div>
            <p className={p.available ? "text-slate-900" : "text-slate-500"}>{p.display}</p>
            {!p.available && <p className="text-xs text-slate-500">{p.reason}</p>}
            {p.available && (
              <details className="text-xs text-slate-600">
                <summary className="cursor-pointer">Why</summary>
                <p className="mt-1">{p.reason} Tested on {p.examples} finished items: error {p.model_error} versus {p.baseline_error} for the naive baseline ({p.metric}).</p>
                {p.neighbours.length > 0 && <ul className="mt-1 list-disc pl-4">{p.neighbours.map((n) => <li key={n.key}>{n.key} {n.title}: {n.outcome} ({Math.round(n.similarity * 100)}% similar)</li>)}</ul>}
              </details>
            )}
          </div>
        ))}
        {q.data && <p className="border-t border-white/60 pt-2 text-xs text-slate-500">{q.data.method}</p>}
      </div>
    </Card>
  );
}

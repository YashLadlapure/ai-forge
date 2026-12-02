export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(value).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function formatDateTime(value: string): string {
  return new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function label(value: string): string {
  return value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export const methodologyLabel: Record<string, string> = {
  agile_scrum: "Agile/Scrum",
  waterfall: "Waterfall",
  iterative: "Iterative",
  incremental: "Incremental",
  v_model: "V-Model",
  spiral: "Spiral",
  hybrid: "Hybrid",
};

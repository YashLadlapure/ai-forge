import { Badge } from "@/components/ui";
import { label } from "@/lib/format";

const typeColor = { requirement: "indigo", epic: "indigo", story: "green", task: "blue", subtask: "slate", bug: "red" } as const;
const prioColor = { low: "slate", medium: "blue", high: "amber", critical: "red" } as const;

export const TypeBadge = ({ type }: { type: string }) => (
  <Badge color={typeColor[type as keyof typeof typeColor] ?? "slate"}>{label(type)}</Badge>
);
export const PriorityBadge = ({ priority }: { priority: string }) => (
  <Badge color={prioColor[priority as keyof typeof prioColor] ?? "slate"}>{label(priority)}</Badge>
);
export const StateBadge = ({ status }: { status: string }) => <Badge color="slate">{label(status)}</Badge>;

import { Badge } from "@/components/ui";
import { label } from "@/lib/format";

const color = { queued: "slate", running: "blue", succeeded: "green", failed: "red", cancelled: "slate" } as const;
export const RunStatusBadge = ({ status }: { status: string }) => <Badge color={color[status as keyof typeof color] ?? "slate"}>{label(status)}</Badge>;

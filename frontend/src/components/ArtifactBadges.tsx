import { Badge } from "@/components/ui";
import { label } from "@/lib/format";

const color = { draft: "slate", in_review: "amber", approved: "green", rejected: "red", archived: "slate" } as const;
export const ArtifactStatusBadge = ({ status }: { status: string }) => (
  <Badge color={color[status as keyof typeof color] ?? "slate"}>{label(status)}</Badge>
);

"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { api } from "./api";
import type { Project } from "./types";

export function useProjectId(): string {
  return useParams<{ projectId: string }>().projectId;
}

export function useProject() {
  const id = useProjectId();
  return useQuery({ queryKey: ["project", id], queryFn: () => api<Project>(`/projects/${id}`) });
}

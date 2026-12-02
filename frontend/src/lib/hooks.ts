"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { api } from "./api";
import type { Project, ProjectMember, Workflow } from "./types";

export function useProjectId(): string {
  return useParams<{ projectId: string }>().projectId;
}

export function useProject() {
  const id = useProjectId();
  return useQuery({ queryKey: ["project", id], queryFn: () => api<Project>(`/projects/${id}`) });
}

export function useWorkflow() {
  const id = useProjectId();
  return useQuery({ queryKey: ["workflow", id], queryFn: () => api<Workflow>(`/projects/${id}/workflow`) });
}

export function useProjectMembers() {
  const id = useProjectId();
  return useQuery({
    queryKey: ["members", id],
    queryFn: () => api<ProjectMember[]>(`/projects/${id}/members`),
  });
}

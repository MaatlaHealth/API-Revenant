"use client";

import { createContext, useContext } from "react";

import { projectPath } from "@/lib/api";
import type { Project } from "@/lib/types";

interface Value {
  project: Project;
  reload: () => void;
}

export const ProjectContext = createContext<Value | null>(null);

export function useProject(): Value & { path: (rest?: string) => string } {
  const value = useContext(ProjectContext);
  if (!value) throw new Error("useProject must be used inside a project workspace");
  return { ...value, path: (rest = "") => projectPath(value.project.id, rest) };
}

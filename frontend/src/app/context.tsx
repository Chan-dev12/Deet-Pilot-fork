// Selected project / equipment, persisted in the URL (?project=&equipment=) and localStorage.
import { createContext, useCallback, useContext, useEffect, useMemo, type ReactNode } from "react";
import { useSearchParams } from "react-router";

const STORAGE_KEY = "dsp.selection";

interface Stored {
  project: string | null;
  equipment: string | null;
}

function readStored(): Stored {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<Stored>;
      return { project: parsed.project ?? null, equipment: parsed.equipment ?? null };
    }
  } catch {
    // storage unavailable or corrupt: start with no selection
  }
  return { project: null, equipment: null };
}

function writeStored(value: Stored): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(value));
  } catch {
    // ignore: selection still lives in the URL
  }
}

interface Selection {
  projectId: string | null;
  equipmentId: string | null;
  /** Selecting a project clears the equipment unless one is given. */
  selectProject: (projectId: string | null, equipmentId?: string | null) => void;
  selectEquipment: (equipmentId: string | null) => void;
  /** Appends the current selection to an in-app path, for links. */
  scopedHref: (path: string) => string;
}

const SelectionContext = createContext<Selection | null>(null);

export function SelectionProvider({ children }: { children: ReactNode }) {
  const [params, setParams] = useSearchParams();
  const urlProject = params.get("project");
  const urlEquipment = params.get("equipment");

  // When the URL carries no selection, restore the stored one (keeps links and reloads stable).
  useEffect(() => {
    if (urlProject) return;
    const stored = readStored();
    if (!stored.project) return;
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.set("project", stored.project!);
        if (stored.equipment) next.set("equipment", stored.equipment);
        return next;
      },
      { replace: true },
    );
  }, [urlProject, setParams]);

  useEffect(() => {
    if (urlProject) writeStored({ project: urlProject, equipment: urlEquipment });
  }, [urlProject, urlEquipment]);

  const update = useCallback(
    (project: string | null, equipment: string | null) => {
      writeStored({ project, equipment });
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        if (project) next.set("project", project);
        else next.delete("project");
        if (equipment) next.set("equipment", equipment);
        else next.delete("equipment");
        return next;
      });
    },
    [setParams],
  );

  const value = useMemo<Selection>(
    () => ({
      projectId: urlProject,
      equipmentId: urlProject ? urlEquipment : null,
      selectProject: (project, equipment = null) => update(project, equipment),
      selectEquipment: (equipment) => update(urlProject, equipment),
      scopedHref: (path) => {
        const q = new URLSearchParams();
        if (urlProject) q.set("project", urlProject);
        if (urlProject && urlEquipment) q.set("equipment", urlEquipment);
        const qs = q.toString();
        if (!qs) return path;
        return `${path}${path.includes("?") ? "&" : "?"}${qs}`;
      },
    }),
    [urlProject, urlEquipment, update],
  );

  return <SelectionContext.Provider value={value}>{children}</SelectionContext.Provider>;
}

export function useSelection(): Selection {
  const ctx = useContext(SelectionContext);
  if (!ctx) throw new Error("useSelection must be used inside <SelectionProvider>");
  return ctx;
}

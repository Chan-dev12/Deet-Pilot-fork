import { useEffect } from "react";
import { Bot, Cpu, LogOut, UserCircle2 } from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router";
import { useLogout, useProjectEquipment, useProjects, useSystemStatus } from "@/api/hooks";
import { Badge, Select } from "@/components/ui";
import { cn } from "@/lib/cn";
import { humanize } from "@/lib/format";
import { useCurrentUser } from "./auth";
import { SelectionProvider, useSelection } from "./context";
import { NAV_ITEMS } from "./nav";

function Sidebar() {
  const { scopedHref } = useSelection();
  return (
    <aside className="flex w-60 shrink-0 flex-col border-r border-slate-800 bg-slate-900 text-slate-300">
      <div className="px-4 py-4">
        <p className="text-base font-semibold text-white">DataSheet Pilot</p>
        <p className="text-xxs text-slate-400">Centrifugal pumps · PDS → MDS → TBE</p>
      </div>
      <nav aria-label="Main" className="flex-1 overflow-y-auto px-2 pb-4">
        <ul className="space-y-0.5">
          {NAV_ITEMS.map(({ path, label, icon: Icon }) => (
            <li key={path}>
              <NavLink
                to={scopedHref(path)}
                end={path === "/"}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm",
                    isActive
                      ? "bg-slate-800 font-medium text-white"
                      : "hover:bg-slate-800/60 hover:text-white",
                  )
                }
              >
                <Icon aria-hidden className="size-4 shrink-0" />
                {label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </aside>
  );
}

function ProjectEquipmentSelectors() {
  const { projectId, equipmentId, selectProject, selectEquipment } = useSelection();
  const projects = useProjects();
  const equipment = useProjectEquipment(projectId);

  // Drop a stale selection (deleted project or equipment from another project).
  useEffect(() => {
    if (projectId && projects.data && !projects.data.some((p) => p.id === projectId)) {
      selectProject(null);
    }
  }, [projectId, projects.data, selectProject]);
  useEffect(() => {
    if (equipmentId && equipment.data && !equipment.data.some((e) => e.id === equipmentId)) {
      selectEquipment(null);
    }
  }, [equipmentId, equipment.data, selectEquipment]);

  return (
    <div className="flex items-center gap-3">
      <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
        Project
        <Select
          className="h-8 w-56"
          value={projectId ?? ""}
          onChange={(e) => selectProject(e.target.value || null)}
          disabled={projects.isPending}
        >
          <option value="">{projects.data?.length ? "Select a project…" : "No projects yet"}</option>
          {projects.data?.map((p) => (
            <option key={p.id} value={p.id}>
              {p.code} · {p.name}
            </option>
          ))}
        </Select>
      </label>
      <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
        Equipment
        <Select
          className="h-8 w-48"
          value={equipmentId ?? ""}
          onChange={(e) => selectEquipment(e.target.value || null)}
          disabled={!projectId || equipment.isPending}
        >
          <option value="">
            {!projectId ? "Select a project first" : equipment.data?.length ? "Select equipment…" : "No equipment yet"}
          </option>
          {equipment.data?.map((eq) => (
            <option key={eq.id} value={eq.id}>
              {eq.tag}
              {eq.service ? ` · ${eq.service}` : ""}
            </option>
          ))}
        </Select>
      </label>
    </div>
  );
}

/** Shows the honest LLM mode label from /system/status (P11). */
function LlmModeChip() {
  const status = useSystemStatus();
  if (!status.data) return null;
  const { llm } = status.data;
  const ai = llm.mode === "ai" && llm.available;
  const Icon = ai ? Bot : Cpu;
  return (
    <Badge tone={ai ? "accent" : "neutral"} title="Extraction and text-classification mode">
      <Icon aria-hidden className="size-3.5" />
      {llm.label}
    </Badge>
  );
}

function UserMenu() {
  const user = useCurrentUser();
  const logout = useLogout();
  const navigate = useNavigate();
  return (
    <div className="flex items-center gap-3">
      <span className="flex items-center gap-1.5 text-sm text-slate-700">
        <UserCircle2 aria-hidden className="size-4 text-slate-500" />
        <span className="font-medium">{user.display_name || user.username}</span>
        <Badge tone="neutral">{humanize(user.role)}</Badge>
      </span>
      <button
        type="button"
        onClick={() =>
          logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) })
        }
        className="flex items-center gap-1 rounded px-2 py-1 text-sm whitespace-nowrap text-slate-600 hover:bg-slate-100 hover:text-slate-900"
      >
        <LogOut aria-hidden className="size-4" />
        Log out
      </button>
    </div>
  );
}

export function AppShell() {
  return (
    <SelectionProvider>
      <div className="flex h-full">
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-line bg-white px-5">
            <ProjectEquipmentSelectors />
            <div className="flex items-center gap-4">
              <LlmModeChip />
              <UserMenu />
            </div>
          </header>
          <main className="flex-1 overflow-y-auto px-6 py-5">
            <Outlet />
          </main>
        </div>
      </div>
    </SelectionProvider>
  );
}

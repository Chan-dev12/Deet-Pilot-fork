import { createBrowserRouter } from "react-router";
import { AuditPage } from "@/features/audit";
import { LoginPage } from "@/features/auth/LoginPage";
import { ClarificationsPage } from "@/features/clarifications";
import { CompliancePage } from "@/features/compliance";
import { DashboardPage } from "@/features/dashboard";
import { DeviationsPage } from "@/features/deviations";
import { DocumentLibraryPage } from "@/features/documents";
import { EquipmentDetailPage, EquipmentPage } from "@/features/equipment";
import { ExtractionPage } from "@/features/extraction";
import { MdsPage } from "@/features/mds";
import { ProjectsPage, ProjectWorkspacePage } from "@/features/projects";
import { ReviewPage } from "@/features/review";
import { SettingsPage } from "@/features/settings";
import { TbePage } from "@/features/tbe";
import { NotFoundPage } from "@/features/NotFoundPage";
import { AppShell } from "./AppShell";
import { RequireAuth } from "./auth";

export const router = createBrowserRouter([
  { path: "/login", element: <LoginPage /> },
  {
    path: "/",
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <DashboardPage /> },
      { path: "projects", element: <ProjectsPage /> },
      { path: "projects/:projectId", element: <ProjectWorkspacePage /> },
      { path: "equipment", element: <EquipmentPage /> },
      { path: "equipment/:equipmentId", element: <EquipmentDetailPage /> },
      { path: "documents", element: <DocumentLibraryPage /> },
      { path: "extraction", element: <ExtractionPage /> },
      { path: "mds", element: <MdsPage /> },
      { path: "review", element: <ReviewPage /> },
      { path: "compliance", element: <CompliancePage /> },
      { path: "clarifications", element: <ClarificationsPage /> },
      { path: "deviations", element: <DeviationsPage /> },
      { path: "tbe", element: <TbePage /> },
      { path: "audit", element: <AuditPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);

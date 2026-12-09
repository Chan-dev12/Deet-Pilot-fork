import {
  BookOpen,
  ClipboardCheck,
  FileSearch,
  FileSpreadsheet,
  FolderKanban,
  History,
  LayoutDashboard,
  ListChecks,
  MessageSquareText,
  Scale,
  Settings,
  TriangleAlert,
  Wrench,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  path: string;
  label: string;
  icon: LucideIcon;
}

/** The 13 navigation sections, in the required order (D21). */
export const NAV_ITEMS: NavItem[] = [
  { path: "/", label: "Dashboard", icon: LayoutDashboard },
  { path: "/projects", label: "Projects", icon: FolderKanban },
  { path: "/equipment", label: "Equipment", icon: Wrench },
  { path: "/documents", label: "Document Library", icon: BookOpen },
  { path: "/extraction", label: "PDS Extraction", icon: FileSearch },
  { path: "/mds", label: "MDS Generation", icon: FileSpreadsheet },
  { path: "/review", label: "Engineer Review", icon: ClipboardCheck },
  { path: "/compliance", label: "Vendor Compliance", icon: ListChecks },
  { path: "/clarifications", label: "Clarifications", icon: MessageSquareText },
  { path: "/deviations", label: "Deviation Register", icon: TriangleAlert },
  { path: "/tbe", label: "Technical Bid Evaluation", icon: Scale },
  { path: "/audit", label: "Audit History", icon: History },
  { path: "/settings", label: "Settings", icon: Settings },
];

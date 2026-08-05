"use client";

import type { LucideIcon } from "lucide-react";
import {
  BookOpen,
  ClipboardCheck,
  FileSignature,
  FlaskConical,
  LayoutDashboard,
  ListTree,
  ScrollText,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
} from "@/components/ui/sidebar";

/**
 * Navigation, ordered as the work is done: learn a pattern, read what was learned,
 * draft from it, review the draft. Documentation, audit and evaluation sit below
 * because they are where you go to understand or check the system rather than to
 * use it.
 */

interface Item {
  title: string;
  href: string;
  icon: LucideIcon;
  hint: string;
}

const SECTIONS: { label: string; items: Item[] }[] = [
  {
    label: "Workflow",
    items: [
      {
        title: "Overview",
        href: "/",
        icon: LayoutDashboard,
        hint: "Where things stand",
      },
      {
        title: "Learn",
        href: "/learn",
        icon: Sparkles,
        hint: "Induce a template from past filings",
      },
      {
        title: "Template",
        href: "/template",
        icon: ListTree,
        hint: "Read and approve what was learned",
      },
      {
        title: "Generate",
        href: "/generate",
        icon: FileSignature,
        hint: "Draft a filing for a new case",
      },
      {
        title: "Review",
        href: "/review",
        icon: ClipboardCheck,
        hint: "Edit a draft and feed the edits back",
      },
    ],
  },
  {
    label: "Evidence",
    items: [
      {
        title: "Documentation",
        href: "/documentation",
        icon: BookOpen,
        hint: "Architecture: agents, code, and the journey",
      },
      {
        title: "Runs",
        href: "/runs",
        icon: ScrollText,
        hint: "Every stage and every model call",
      },
      {
        title: "Evaluation",
        href: "/evaluation",
        icon: FlaskConical,
        hint: "Does it generalise?",
      },
    ],
  },
];

export function AppSidebar() {
  const pathname = usePathname();

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="h-14 justify-center border-sidebar-border border-b px-4">
        <Link href="/" className="flex items-center gap-2.5 overflow-hidden">
          <span className="flex size-7 shrink-0 items-center justify-center rounded bg-sidebar-primary font-semibold text-[15px] text-sidebar-primary-foreground">
            §
          </span>
          <span className="flex flex-col leading-tight group-data-[collapsible=icon]:hidden">
            <span className="font-semibold text-sidebar-foreground text-sm">
              Pattern System
            </span>
            <span className="text-[11px] text-sidebar-foreground/60">
              Legal drafting
            </span>
          </span>
        </Link>
      </SidebarHeader>

      <SidebarContent className="pt-2">
        {SECTIONS.map((section) => (
          <SidebarGroup key={section.label}>
            <SidebarGroupLabel className="text-[11px] text-sidebar-foreground/50 uppercase tracking-wider">
              {section.label}
            </SidebarGroupLabel>
            <SidebarMenu>
              {section.items.map((item) => (
                <SidebarMenuItem key={item.href}>
                  <SidebarMenuButton
                    asChild
                    isActive={pathname === item.href}
                    tooltip={`${item.title} — ${item.hint}`}
                  >
                    <Link href={item.href}>
                      <item.icon />
                      <span>{item.title}</span>
                    </Link>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroup>
        ))}
      </SidebarContent>
    </Sidebar>
  );
}

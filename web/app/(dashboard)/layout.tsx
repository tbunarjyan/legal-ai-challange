"use client";

import { PanelLeftIcon } from "lucide-react";
import { AppSidebar } from "@/components/app-sidebar";
import { BackendPicker } from "@/components/backend-picker";
import {
  HeaderActionsProvider,
  useHeaderActions,
} from "@/components/header-actions";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import {
  SidebarInset,
  SidebarProvider,
  useSidebar,
} from "@/components/ui/sidebar";

function Header() {
  const { toggleSidebar } = useSidebar();
  const { actions } = useHeaderActions();

  return (
    <header className="flex h-14 shrink-0 items-center gap-2 border-b px-2">
      <Button
        variant="ghost"
        size="icon"
        className="size-8 cursor-pointer"
        onClick={toggleSidebar}
        aria-label="Toggle navigation"
      >
        <PanelLeftIcon />
      </Button>
      <Separator orientation="vertical" className="h-4" />
      <BackendPicker />
      {actions && (
        <div className="ml-auto flex items-center gap-2">{actions}</div>
      )}
    </header>
  );
}

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <SidebarProvider>
      <div className="flex h-dvh w-full">
        <AppSidebar />
        <SidebarInset className="min-w-0">
          <HeaderActionsProvider>
            <Header />
            <div className="flex-1 overflow-auto px-6 py-6">{children}</div>
          </HeaderActionsProvider>
        </SidebarInset>
      </div>
    </SidebarProvider>
  );
}

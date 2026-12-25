import {
  Bot,
  Brain,
  Cpu,
  FileText,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Plus,
  Search,
  Settings,
  Trash2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { ChatSession, ViewTab } from "@/types/tael";

interface SidebarProps {
  activeTab: ViewTab;
  onSelectTab: (tab: ViewTab) => void;
  sessions: ChatSession[];
  activeSessionId: string | null;
  onSelectSession: (sessionId: string) => void;
  onNewChat: () => void;
  onDeleteSession: (sessionId: string) => void;
  onRenameSession?: (sessionId: string, title: string) => void;
  onOpenSearch?: () => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
}

const NAV_ITEMS: Array<{
  id: ViewTab;
  label: string;
  icon: typeof MessageSquare;
  badge?: string;
}> = [
  { id: "chat", label: "Chat", icon: MessageSquare },
  { id: "documents", label: "Documents", icon: FileText },
  { id: "memory", label: "Memory", icon: Brain },
  { id: "models", label: "Models", icon: Cpu },
  { id: "agent", label: "Agent", icon: Bot, badge: "Soon" },
  { id: "settings", label: "Settings", icon: Settings },
];

export function Sidebar({
  activeTab,
  onSelectTab,
  sessions,
  activeSessionId,
  onSelectSession,
  onNewChat,
  onDeleteSession,
  onRenameSession,
  onOpenSearch,
  collapsed,
  onToggleCollapse,
}: SidebarProps) {
  return (
    <aside
      className={cn(
        "flex h-full shrink-0 flex-col border-r border-border bg-secondary/30 transition-[width] duration-150",
        collapsed ? "w-16" : "w-64"
      )}
    >
      <div
        className={cn(
          "flex items-center border-b border-border py-3",
          collapsed ? "flex-col gap-2 px-2" : "justify-between px-4"
        )}
      >
        {!collapsed && (
          <div className="min-w-0">
            <h1 className="text-sm font-semibold tracking-tight">TAEL</h1>
            <p className="truncate text-[11px] text-muted-foreground">Local AI Platform</p>
          </div>
        )}
        <div className={cn("flex items-center gap-1", collapsed && "flex-col")}>
          <Button
            size="icon"
            variant="ghost"
            onClick={onToggleCollapse}
            title={collapsed ? "Expand sidebar (Ctrl+B)" : "Collapse sidebar (Ctrl+B)"}
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </Button>
          {onOpenSearch && (
            <Button size="icon" variant="ghost" onClick={onOpenSearch} title="Search (Ctrl+K)">
              <Search className="h-4 w-4" />
            </Button>
          )}
          <Button size="icon" variant="outline" onClick={onNewChat} title="New Chat (Ctrl+N)">
            <Plus className="h-4 w-4" />
          </Button>
        </div>
      </div>

      <nav className="space-y-1 border-b border-border p-2">
        {NAV_ITEMS.map(({ id, label, icon: Icon, badge }) => (
          <button
            key={id}
            type="button"
            onClick={() => onSelectTab(id)}
            title={collapsed ? (badge ? `${label} (${badge})` : label) : undefined}
            className={cn(
              "flex w-full items-center rounded-md py-2 text-xs font-medium transition-colors",
              collapsed ? "justify-center px-2" : "justify-between px-3",
              activeTab === id
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:bg-secondary hover:text-foreground"
            )}
          >
            <span className={cn("flex items-center", !collapsed && "gap-2.5")}>
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span>{label}</span>}
            </span>
            {!collapsed && badge && (
              <span
                className={cn(
                  "rounded px-1.5 py-0.5 text-[10px] font-medium",
                  activeTab === id
                    ? "bg-primary-foreground/20 text-primary-foreground"
                    : "bg-secondary text-muted-foreground"
                )}
              >
                {badge}
              </span>
            )}
          </button>
        ))}
      </nav>

      {!collapsed && (
        <div className="flex-1 overflow-y-auto p-2">
          <p className="px-2 pb-1.5 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            Conversations
          </p>
          {sessions.length === 0 ? (
            <p className="px-2 py-2 text-xs text-muted-foreground">No saved chats yet.</p>
          ) : (
            <ul className="space-y-1">
              {sessions.map((s) => (
                <li
                  key={s.id}
                  className={cn(
                    "group flex items-center justify-between rounded-md px-2.5 py-1.5 text-xs",
                    activeSessionId === s.id
                      ? "bg-secondary font-medium text-foreground"
                      : "text-muted-foreground hover:bg-secondary/60 hover:text-foreground"
                  )}
                >
                  <button
                    type="button"
                    onClick={() => {
                      onSelectSession(s.id);
                      onSelectTab("chat");
                    }}
                    className="flex-1 truncate text-left"
                  >
                    {s.title}
                  </button>
                  {onRenameSession && (
                    <button
                      type="button"
                      onClick={() => {
                        const next = window.prompt("Rename conversation:", s.title);
                        if (next && next.trim()) onRenameSession(s.id, next.trim());
                      }}
                      className="ml-1 opacity-0 transition-opacity hover:text-foreground group-hover:opacity-100"
                      title="Rename chat"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => onDeleteSession(s.id)}
                    className="ml-1 opacity-0 transition-opacity hover:text-foreground group-hover:opacity-100"
                    title="Delete chat"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </aside>
  );
}

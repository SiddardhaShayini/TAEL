import React, { useEffect, useState } from "react";
import { Brain, FileText, MessageSquare, Search, X } from "lucide-react";
import { taelIpc } from "@/lib/ipc";
import type { GlobalSearchResult } from "@/types/tael";

interface GlobalSearchModalProps {
  open: boolean;
  onClose: () => void;
  onSelectSession: (sessionId: string) => void;
  onSelectDocumentsTab: () => void;
  onSelectMemoryTab: () => void;
}

const SCOPES: Array<{ id: "all" | "documents" | "chats" | "memories"; label: string }> = [
  { id: "all", label: "All" },
  { id: "documents", label: "Documents" },
  { id: "chats", label: "Chats" },
  { id: "memories", label: "Memory" },
];

export function GlobalSearchModal({
  open,
  onClose,
  onSelectSession,
  onSelectDocumentsTab,
  onSelectMemoryTab,
}: GlobalSearchModalProps) {
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState<"all" | "documents" | "chats" | "memories">("all");
  const [results, setResults] = useState<GlobalSearchResult[]>([]);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) return;
    setSearching(true);
    try {
      setResults(await taelIpc.globalSearch(trimmed, scope, 15));
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-background/80 pt-16 backdrop-blur-sm">
      <div className="w-full max-w-xl rounded-lg border border-border bg-background shadow-lg">
        <form onSubmit={handleSearch} className="flex items-center gap-2 border-b border-border px-4 py-3">
          <Search className="h-4 w-4 text-muted-foreground" />
          <input
            autoFocus
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search documents, chats, and memories... (Enter to search)"
            className="flex-1 bg-transparent text-sm focus:outline-none"
          />
          <button type="button" onClick={onClose} className="rounded p-1 hover:bg-secondary">
            <X className="h-4 w-4" />
          </button>
        </form>

        <div className="flex gap-1.5 border-b border-border px-4 py-2 text-xs">
          {SCOPES.map((s) => (
            <button
              key={s.id}
              type="button"
              onClick={() => setScope(s.id)}
              className={`rounded px-2.5 py-1 ${
                scope === s.id ? "bg-primary text-primary-foreground" : "bg-secondary/60 hover:bg-secondary"
              }`}
            >
              {s.label}
            </button>
          ))}
        </div>

        <div className="max-h-80 overflow-y-auto p-3">
          {searching ? (
            <p className="py-6 text-center text-xs text-muted-foreground">Searching locally...</p>
          ) : results.length === 0 ? (
            <p className="py-6 text-center text-xs text-muted-foreground">
              {query.trim() ? "No matching local results." : "Type a keyword or question and press Enter."}
            </p>
          ) : (
            <ul className="space-y-2">
              {results.map((item) => (
                <li key={`${item.kind}-${item.id}`}>
                  <button
                    type="button"
                    onClick={() => {
                      if (item.kind === "chat" && item.session_id) {
                        onSelectSession(item.session_id);
                      } else if (item.kind === "document") {
                        onSelectDocumentsTab();
                      } else {
                        onSelectMemoryTab();
                      }
                      onClose();
                    }}
                    className="w-full rounded-md border border-border p-2.5 text-left hover:bg-secondary/50"
                  >
                    <div className="mb-1 flex items-center gap-1.5 text-[11px] font-medium">
                      {item.kind === "document" && <FileText className="h-3.5 w-3.5" />}
                      {item.kind === "chat" && <MessageSquare className="h-3.5 w-3.5" />}
                      {item.kind === "memory" && <Brain className="h-3.5 w-3.5" />}
                      <span>{item.title}</span>
                    </div>
                    <p className="line-clamp-2 text-xs text-muted-foreground">{item.snippet}</p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}

import React, { useMemo, useState } from "react";
import { Pencil, Plus, Search, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { MemoryItem, MemorySettings } from "@/types/tael";

interface MemoryViewProps {
  settings: MemorySettings;
  memories: MemoryItem[];
  onUpdateSettings: (patch: Partial<MemorySettings>) => Promise<void>;
  onAddMemory: (category: MemoryItem["category"], content: string) => Promise<boolean>;
  onEditMemory: (memoryId: string, content: string) => Promise<void>;
  onDeleteMemory: (memoryId: string) => Promise<void>;
}

export function MemoryView({
  settings,
  memories,
  onUpdateSettings,
  onAddMemory,
  onEditMemory,
  onDeleteMemory,
}: MemoryViewProps) {
  const [newContent, setNewContent] = useState("");
  const [newCategory, setNewCategory] = useState<MemoryItem["category"]>("long_term");
  const [searchQuery, setSearchQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState<"all" | MemoryItem["category"]>("all");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingText, setEditingText] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [clearing, setClearing] = useState(false);

  const filteredMemories = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return memories.filter((m) => {
      if (categoryFilter !== "all" && m.category !== categoryFilter) return false;
      if (q && !m.content.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [memories, searchQuery, categoryFilter]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newContent.trim()) return;
    setNotice(null);
    const stored = await onAddMemory(newCategory, newContent.trim());
    if (!stored) {
      setNotice(`Enable the matching memory switch before saving '${newCategory}' memories.`);
      return;
    }
    setNewContent("");
  };

  const handleClearFiltered = async () => {
    if (filteredMemories.length === 0 || clearing) return;
    if (
      !window.confirm(
        `Delete ${filteredMemories.length} ${categoryFilter === "all" ? "" : `${categoryFilter} `}memor${
          filteredMemories.length === 1 ? "y" : "ies"
        }?`
      )
    ) {
      return;
    }
    setClearing(true);
    try {
      for (const mem of filteredMemories) {
        await onDeleteMemory(mem.id);
      }
    } finally {
      setClearing(false);
    }
  };

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-3xl space-y-6">
        <div>
          <h2 className="text-lg font-semibold">Memory &amp; Privacy Controls</h2>
          <p className="text-xs text-muted-foreground">
            You own all local memory. Turning a switch OFF immediately blocks writes and retrieval
            for that tier.
          </p>
        </div>

        <div className="divide-y divide-border rounded-md border border-border">
          <label className="flex cursor-pointer items-center justify-between px-4 py-3 text-xs">
            <div>
              <p className="font-medium">Remember Chats</p>
              <p className="text-muted-foreground">
                Persist conversations to local SQLite (`tael.db`). When OFF, chats stay in RAM only.
              </p>
            </div>
            <input
              type="checkbox"
              checked={settings.remember_chats}
              onChange={(e) => void onUpdateSettings({ remember_chats: e.target.checked })}
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between px-4 py-3 text-xs">
            <div>
              <p className="font-medium">Remember Personal Information</p>
              <p className="text-muted-foreground">
                Allow storing personal facts (name, location, role). Default OFF.
              </p>
            </div>
            <input
              type="checkbox"
              checked={settings.remember_personal_info}
              onChange={(e) => void onUpdateSettings({ remember_personal_info: e.target.checked })}
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between px-4 py-3 text-xs">
            <div>
              <p className="font-medium">Remember Long-Term Memories</p>
              <p className="text-muted-foreground">
                Allow storing cross-session preferences and project context. Default OFF.
              </p>
            </div>
            <input
              type="checkbox"
              checked={settings.remember_long_term}
              onChange={(e) => void onUpdateSettings({ remember_long_term: e.target.checked })}
            />
          </label>
        </div>

        <form onSubmit={handleAdd} className="flex gap-2">
          <select
            value={newCategory}
            onChange={(e) => setNewCategory(e.target.value as MemoryItem["category"])}
            className="rounded-md border border-border bg-background px-2.5 py-2 text-xs"
          >
            <option value="long_term">long_term</option>
            <option value="preference">preference</option>
            <option value="personal">personal</option>
          </select>
          <input
            type="text"
            value={newContent}
            onChange={(e) => setNewContent(e.target.value)}
            placeholder="Add a memory note manually..."
            className="flex-1 rounded-md border border-border bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
          />
          <Button type="submit" disabled={!newContent.trim()}>
            <Plus className="h-4 w-4" />
            Save
          </Button>
        </form>

        {notice && <p className="text-xs text-muted-foreground">{notice}</p>}

        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Stored Memories ({filteredMemories.length}
              {filteredMemories.length !== memories.length ? ` of ${memories.length}` : ""})
            </h3>
            <div className="flex items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-muted-foreground" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search memories..."
                  className="rounded-md border border-border bg-background py-1.5 pl-8 pr-2.5 text-xs focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>
              <select
                value={categoryFilter}
                onChange={(e) =>
                  setCategoryFilter(e.target.value as "all" | MemoryItem["category"])
                }
                className="rounded-md border border-border bg-background px-2 py-1.5 text-xs"
              >
                <option value="all">All tiers</option>
                <option value="long_term">long_term</option>
                <option value="preference">preference</option>
                <option value="personal">personal</option>
              </select>
              {filteredMemories.length > 0 && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={clearing}
                  onClick={() => void handleClearFiltered()}
                  className="text-red-600 hover:bg-red-500/10"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  {clearing ? "Clearing..." : "Clear"}
                </Button>
              )}
            </div>
          </div>

          {filteredMemories.length === 0 ? (
            <p className="rounded-md border border-border p-4 text-xs text-muted-foreground">
              {memories.length === 0 ? "No stored memories." : "No memories match your filter."}
            </p>
          ) : (
            <div className="divide-y divide-border rounded-md border border-border">
              {filteredMemories.map((mem) => (
                <div
                  key={mem.id}
                  className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs"
                >
                  {editingId === mem.id ? (
                    <div className="flex flex-1 gap-2">
                      <input
                        type="text"
                        value={editingText}
                        onChange={(e) => setEditingText(e.target.value)}
                        className="flex-1 rounded-md border border-border px-2 py-1 text-xs"
                      />
                      <Button
                        size="sm"
                        onClick={() => {
                          void onEditMemory(mem.id, editingText).then(() => setEditingId(null));
                        }}
                      >
                        Save
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => setEditingId(null)}>
                        Cancel
                      </Button>
                    </div>
                  ) : (
                    <>
                      <div>
                        <span className="mr-2 rounded bg-secondary px-1.5 py-0.5 text-[10px] font-medium">
                          {mem.category}
                        </span>
                        <span>{mem.content}</span>
                      </div>
                      <div className="flex shrink-0 gap-1">
                        <Button
                          size="icon"
                          variant="ghost"
                          onClick={() => {
                            setEditingId(mem.id);
                            setEditingText(mem.content);
                          }}
                          title="Edit memory"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          size="icon"
                          variant="ghost"
                          onClick={() => void onDeleteMemory(mem.id)}
                          title="Delete memory"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

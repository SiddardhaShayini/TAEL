import type { AppearanceSettings, FontFamilyPreset, FontSizePreset, ThemeMode } from "@/types/tael";

const STORAGE_KEY = "tael.appearance.v1";

export const DEFAULT_APPEARANCE: AppearanceSettings = {
  theme: "system",
  fontSize: "md",
  fontFamily: "system",
  density: "comfortable",
  sidebarCollapsed: false,
};

export function loadStoredAppearance(): AppearanceSettings {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...DEFAULT_APPEARANCE };
    const parsed = JSON.parse(raw) as Partial<AppearanceSettings>;
    return {
      theme: parsed.theme === "dark" || parsed.theme === "light" || parsed.theme === "system" ? parsed.theme : "system",
      fontSize: parsed.fontSize === "sm" || parsed.fontSize === "md" || parsed.fontSize === "lg" ? parsed.fontSize : "md",
      fontFamily: parsed.fontFamily === "system" || parsed.fontFamily === "sans" || parsed.fontFamily === "mono" ? parsed.fontFamily : "system",
      density: parsed.density === "compact" || parsed.density === "comfortable" ? parsed.density : "comfortable",
      sidebarCollapsed: Boolean(parsed.sidebarCollapsed),
    };
  } catch {
    return { ...DEFAULT_APPEARANCE };
  }
}

export function saveStoredAppearance(settings: AppearanceSettings): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
  } catch {
    // Ignore storage quota errors in restricted webviews.
  }
}

export function resolveTheme(theme: ThemeMode): "dark" | "light" {
  if (theme === "dark" || theme === "light") return theme;
  if (typeof window !== "undefined" && window.matchMedia) {
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  return "light";
}

const FONT_SIZE_PX: Record<FontSizePreset, string> = {
  sm: "13px",
  md: "14px",
  lg: "16px",
};

const FONT_FAMILY_STACK: Record<FontFamilyPreset, string> = {
  system: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
  sans: '"Inter", "Segoe UI", system-ui, sans-serif',
  mono: '"Cascadia Code", "JetBrains Mono", Consolas, monospace',
};

export function applyAppearanceToDocument(settings: AppearanceSettings): "dark" | "light" {
  const root = document.documentElement;
  const resolved = resolveTheme(settings.theme);

  if (resolved === "dark") {
    root.classList.add("dark");
  } else {
    root.classList.remove("dark");
  }
  root.style.colorScheme = resolved;
  root.style.setProperty("--tael-font-size", FONT_SIZE_PX[settings.fontSize]);
  root.style.setProperty("--tael-font-family", FONT_FAMILY_STACK[settings.fontFamily]);
  root.dataset.density = settings.density;

  return resolved;
}

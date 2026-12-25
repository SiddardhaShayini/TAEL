import { useCallback, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import type { DbHealthResponse, HealthResponse } from "@/types/health";

export function useBackendHealth() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [dbHealth, setDbHealth] = useState<DbHealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  const checkHealth = useCallback(async () => {
    setChecking(true);
    setError(null);
    try {
      const [pingResp, dbResp] = await Promise.all([
        invoke<HealthResponse>("ping"),
        invoke<DbHealthResponse>("db_health"),
      ]);
      setHealth(pingResp);
      setDbHealth(dbResp);
    } catch (err) {
      setHealth(null);
      setDbHealth(null);
      setError(
        err instanceof Error
          ? err.message
          : "Tauri IPC unavailable (running outside the desktop shell)."
      );
    } finally {
      setChecking(false);
    }
  }, []);

  return { health, dbHealth, error, checking, checkHealth };
}

export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  offline_only: boolean;
}

export interface DbHealthResponse {
  ok: boolean;
  schema_version: number;
  table_count: number;
  db_path: string;
}

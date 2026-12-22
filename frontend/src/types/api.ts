export interface HealthResponse {
  status: string;
  application: string;
  version: string;
  environment: string;
}

export interface ReadinessResponse {
  status: string;
  database: string;
}

export interface ApiErrorResponse {
  detail?: string;
}
import api from "@/services/api";

import type {
  HealthResponse,
  ReadinessResponse,
} from "@/types/api";

export async function getApiHealth(): Promise<HealthResponse> {
  const response = await api.get<HealthResponse>("/health");

  return response.data;
}

export async function getDatabaseHealth(): Promise<ReadinessResponse> {
  const response = await api.get<ReadinessResponse>("/health/ready");

  return response.data;
}
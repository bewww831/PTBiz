import { useQuery } from "@tanstack/react-query";

import {
  getApiHealth,
  getDatabaseHealth,
} from "@/services/health.service";

export function useSystemHealth() {
  const apiHealth = useQuery({
    queryKey: ["system", "api-health"],
    queryFn: getApiHealth,
    refetchInterval: 30000,
    staleTime: 10000,
    retry: 1,
  });

  const databaseHealth = useQuery({
    queryKey: ["system", "database-health"],
    queryFn: getDatabaseHealth,
    refetchInterval: 30000,
    staleTime: 10000,
    retry: 1,
    enabled: apiHealth.isSuccess,
  });

  return {
    apiHealth,
    databaseHealth,
  };
}
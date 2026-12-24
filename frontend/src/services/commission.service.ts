import api from "./api";
import type { CommissionFilters, CommissionReport } from "@/types/commission";

export async function getCommissionReport(filters: CommissionFilters): Promise<CommissionReport> {
  const response = await api.get<CommissionReport>("/commissions/report", {
    params: filters,
  });
  return response.data;
}

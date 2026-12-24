import api from "./api";
import type {
  BatchConfirm, BatchDetail, BatchFilters, BatchListFilters,
  BatchPreview, BatchSummary, BillingRun, SalesmanOption,
} from "@/types/billingBatch";

const BASE = "/billing-batches";
export async function previewBillingBatch(filters: BatchFilters) {
  return (await api.post<BatchPreview>(BASE + "/preview", filters)).data;
}
export async function confirmBillingBatch(data: BatchConfirm) {
  return (await api.post<BillingRun>(BASE + "/confirm", data)).data;
}
export async function getBillingBatches(filters: BatchListFilters) {
  return (await api.get<BatchSummary[]>(BASE, { params: filters })).data;
}
export async function getBillingBatch(id: string) {
  return (await api.get<BatchDetail>(BASE + "/" + encodeURIComponent(id))).data;
}
export async function getBillingRun(id: string) {
  return (await api.get<BillingRun>(BASE + "/runs/" + encodeURIComponent(id))).data;
}
export async function getBatchSalesmen(): Promise<SalesmanOption[]> {
  const found = new Map<string, SalesmanOption>();
  const limit = 100;
  for (let skip = 0; ; skip += limit) {
    const { data } = await api.get<SalesmanOption[]>("/salesmen", {
      params: { skip, limit, include_inactive: true },
    });
    if (!Array.isArray(data)) throw new Error("Unexpected salesman list response.");
    for (const row of data) {
      if (found.has(row.id)) throw new Error("Salesman pagination returned duplicate records.");
      found.set(row.id, row);
    }
    if (data.length < limit) break;
  }
  return [...found.values()].sort((a, b) => a.name.localeCompare(b.name));
}

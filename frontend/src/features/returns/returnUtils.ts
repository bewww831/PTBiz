import { isAxiosError } from "axios";

export function money(value: string) {
  const [whole, fraction = ""] = value.split(".");
  return whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",")
    + "." + fraction.replace(/0+$/, "").padEnd(2, "0");
}

export function dateLabel(value: string) {
  const [year, month, day] = value.slice(0, 10).split("-");
  return year && month && day ? `${day}/${month}/${year}` : value;
}

export function todayBangkok() {
  return new Date(Date.now() + 7 * 60 * 60 * 1000).toISOString().slice(0, 10);
}

export function validQuantity(value: string, max: number) {
  return /^\d+$/.test(value) && Number.isSafeInteger(Number(value))
    && Number(value) >= 1 && Number(value) <= max;
}

// If a response is ambiguous, retry the exact same request ID. Clear the
// pending request only when a known rejection or a successful reply arrives.
export function definitelyRejected(error: unknown) {
  if (!isAxiosError(error)) return false;
  const status = error.response?.status;
  return status !== undefined && [400, 401, 403, 404, 409, 422].includes(status);
}

export function newRequestId() {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export type HistoryPreset = "month" | "lastMonth" | "year" | "all" | "custom";
export interface BatchHistoryState {
  preset: HistoryPreset;
  from: string;
  to: string;
  owner: string;
  search: string;
  page: number;
}

export const HISTORY_PAGE_SIZE = 20;
export function initialHistory(): BatchHistoryState {
  return { preset: "month", from: "", to: "", owner: "", search: "", page: 0 };
}

// The caller supplies the Bangkok calendar date. Use UTC for calendar arithmetic
// so the browser's timezone and daylight-saving rules cannot shift a date.
export function historyRange(state: BatchHistoryState, today: string) {
  const year = Number(today.slice(0, 4));
  const month = Number(today.slice(5, 7));
  const iso = (y: number, m: number, d: number) =>
    new Date(Date.UTC(y, m - 1, d)).toISOString().slice(0, 10);
  switch (state.preset) {
    case "month": return { date_from: iso(year, month, 1), date_to: iso(year, month + 1, 0) };
    case "lastMonth": return { date_from: iso(year, month - 1, 1), date_to: iso(year, month, 0) };
    case "year": return { date_from: iso(year, 1, 1), date_to: iso(year, 12, 31) };
    case "custom": return { date_from: state.from, date_to: state.to };
    case "all": return {};
  }
}

export function validHistory(state: BatchHistoryState) {
  return state.preset !== "custom" || Boolean(state.from && state.to && state.from <= state.to);
}

export function historyQuery(state: BatchHistoryState, today: string) {
  return {
    ...historyRange(state, today),
    search: state.search.trim() || undefined,
    direct_only: state.owner === "direct" || undefined,
    salesman_id: state.owner && state.owner !== "direct" ? state.owner : undefined,
    skip: state.page * HISTORY_PAGE_SIZE,
    // One extra row provides a next-page indicator without a count query.
    limit: HISTORY_PAGE_SIZE + 1,
  };
}

import test from "node:test";
import assert from "node:assert/strict";
import { initialHistory, historyQuery, historyRange, validHistory } from "../src/features/billing/billingBatchHistory.ts";

test("Bangkok calendar presets handle leap years and January rollover", () => {
  const initial = initialHistory();
  assert.deepEqual(historyRange(initial, "2026-12-24"), {date_from:"2026-12-01",date_to:"2026-12-31"});
  assert.deepEqual(historyRange({...initial,preset:"lastMonth"}, "2027-01-01"), {date_from:"2026-12-01",date_to:"2026-12-31"});
  assert.deepEqual(historyRange({...initial,preset:"lastMonth"}, "2028-03-01"), {date_from:"2028-02-01",date_to:"2028-02-29"});
  assert.deepEqual(historyRange({...initial,preset:"year"}, "2026-12-24"), {date_from:"2026-01-01",date_to:"2026-12-31"});
  assert.deepEqual(historyRange({...initial,preset:"all"}, "2026-12-24"), {});
});
test("custom validation and pagination", () => {
  const state = {...initialHistory(),preset:"custom",from:"2026-11-01",to:"2026-11-30",owner:"direct",search:"  BILL-1 ",page:2};
  assert.equal(validHistory(state),true);
  assert.equal(validHistory({...state,to:"2026-10-01"}),false);
  const query = historyQuery(state,"2026-12-24");
  assert.equal(query.skip,40);
  assert.equal(query.limit,21);
  assert.equal(query.direct_only,true);
  assert.equal(query.salesman_id,undefined);
  assert.equal(query.search,"BILL-1");
  assert.equal(historyQuery({...state,owner:"rep"},"2026-12-24").salesman_id,"rep");
});

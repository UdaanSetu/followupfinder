import test from "node:test";
import assert from "node:assert/strict";
import {
  EVENT_STATUSES,
  EVENT_TYPES,
  FOLLOWUP_ACTIONS,
  FOLLOWUP_STATUSES,
} from "../src/types/api.ts";
import { buildTraceHeaders, getActiveFlow, startFlow } from "../src/lib/telemetry.ts";

test("mobile app domain constants cover AI and backend contracts", () => {
  assert.ok(EVENT_TYPES.includes("quotation"));
  assert.ok(EVENT_STATUSES.includes("planned"));
  assert.ok(FOLLOWUP_ACTIONS.includes("call"));
  assert.ok(FOLLOWUP_STATUSES.includes("pending"));
  assert.ok(FOLLOWUP_STATUSES.includes("completed"));
  assert.ok(FOLLOWUP_STATUSES.includes("cancelled"));
});

test("mobile telemetry generates W3C traceparent and flow step headers", () => {
  const flow = startFlow();
  assert.match(flow.flowId, /^flow-mob-[0-9a-f]{12}$/);
  assert.match(flow.traceId, /^[0-9a-f]{32}$/);

  const headers = buildTraceHeaders("2_ai_extract");
  assert.equal(headers["X-Flow-ID"], getActiveFlow().flowId);
  assert.equal(headers["X-Flow-Step"], "2_ai_extract");
  assert.match(headers["X-Correlation-ID"], /^ff-mob-[0-9a-f]{14}$/);
  assert.match(headers.traceparent, new RegExp(`^00-${flow.traceId}-[0-9a-f]{16}-01$`));
});

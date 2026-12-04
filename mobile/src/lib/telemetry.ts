export type FlowStep =
  | "1_login"
  | "1_register"
  | "2_ai_extract"
  | "3_popup_validate"
  | "3_manual_submit"
  | "4_approve_save"
  | "dashboard"
  | "followup_action"
  | "contact_action"
  | "health";

function randomHex(byteLen: number): string {
  const bytes = new Uint8Array(byteLen);
  if (typeof globalThis.crypto !== "undefined" && typeof globalThis.crypto.getRandomValues === "function") {
    globalThis.crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < byteLen; i += 1) {
      bytes[i] = Math.floor(Math.random() * 256);
    }
  }
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

let activeFlowId = `flow-mob-${randomHex(6)}`;
let activeTraceId = randomHex(16);

export function startFlow(): { flowId: string; traceId: string } {
  activeFlowId = `flow-mob-${randomHex(6)}`;
  activeTraceId = randomHex(16);
  return { flowId: activeFlowId, traceId: activeTraceId };
}

export function getActiveFlow(): { flowId: string; traceId: string } {
  return { flowId: activeFlowId, traceId: activeTraceId };
}

export function buildTraceHeaders(step: FlowStep): Record<string, string> {
  const spanId = randomHex(8);
  const correlationId = `ff-mob-${randomHex(7)}`;
  return {
    "X-Correlation-ID": correlationId,
    "X-Flow-ID": activeFlowId,
    "X-Flow-Step": step,
    traceparent: `00-${activeTraceId}-${spanId}-01`,
  };
}

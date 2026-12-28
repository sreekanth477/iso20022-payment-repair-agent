import type { Payment, Tier } from "./types";
export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, { ...init, headers: { "Content-Type": "application/json", ...init?.headers }, cache: "no-store" });
  if (!response.ok) { const message = await response.text().catch(() => ""); throw new Error(message || `Request failed (${response.status})`); }
  return response.status === 204 ? undefined as T : response.json() as Promise<T>;
}
export function normalizePayments(payload: unknown): Payment[] {
  const rows = Array.isArray(payload) ? payload : (payload as { exceptions?: unknown[]; items?: unknown[]; payments?: unknown[] })?.exceptions ?? (payload as { items?: unknown[] })?.items ?? (payload as { payments?: unknown[] })?.payments ?? [];
  return rows.map((row, index) => {
    const x = row as Record<string, unknown>;
    const tierValue = Number(x.tier ?? x.risk_tier ?? x.riskTier ?? 2);
    const rawXml = String(x.raw_xml ?? x.rawXml ?? ""); const repairedXml = String(x.repaired_xml ?? x.repairedXml ?? "");
    return { id: String(x.id ?? x.case_id ?? x.caseId ?? `CASE-${String(index + 1).padStart(2,"0")}`), uetr: String(x.uetr ?? "—"), amount: Number(x.amount ?? 0), currency: String(x.currency ?? "USD"), tier: (tierValue >= 3 ? 3 : tierValue <= 1 ? 1 : 2) as Tier, status: String(x.status ?? "Pending review"), ruleId: String(x.rule_id ?? x.ruleId ?? "CBPR_ADDR_STRUCT_2026"), rawXml, repairedXml, formattedRawXml: String(x.formatted_raw_xml ?? x.formattedRawXml ?? rawXml), formattedRepairedXml: String(x.formatted_repaired_xml ?? x.formattedRepairedXml ?? repairedXml), msgType: String(x.msg_type ?? x.msgType ?? "pacs.008.001.08"), paymentState: String(x.payment_state ?? x.paymentState ?? "REJECTED_PRE_SETTLEMENT"), schemaProfile: String(x.schema_profile ?? x.schemaProfile ?? "SWIFT CBPR+ · ISO 20022 pacs.008.001.08"), paymentRail: String(x.payment_rail ?? x.paymentRail ?? "SWIFT CBPR+"), xpath: String(x.xpath ?? "//Cdtr/PstlAdr"), citation: String(x.rule_citation ?? x.citation ?? "ISO 20022 · CBPR+ Usage Guidelines"), confidence: Number(x.confidence ?? 0.96), source: String(x.reference_source ?? x.source ?? "Verified party directory"), rationale: String(x.rationale ?? x.reasoning ?? "Payment data was checked against the applicable message standards and verified reference records."), blockedReason: x.blocked_reason ? String(x.blocked_reason) : undefined, investigationXml: x.investigation_xml ? String(x.investigation_xml) : undefined };
  });
}

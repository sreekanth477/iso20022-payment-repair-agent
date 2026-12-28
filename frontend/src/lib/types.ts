export type Tier = 1 | 2 | 3;
export type Payment = { id: string; uetr: string; amount: number; currency: string; tier: Tier; status: string; ruleId: string; rawXml: string; repairedXml: string; formattedRawXml?: string; formattedRepairedXml?: string; msgType?: string; paymentState?: string; schemaProfile?: string; paymentRail?: string; xpath: string; citation: string; confidence: number; source: string; rationale: string; blockedReason?: string; investigationXml?: string; maker?: string; checker?: string };
export type Event = { time: string; title: string; detail: string; tone?: string };

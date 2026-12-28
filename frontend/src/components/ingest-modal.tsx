"use client";

import { useState } from "react";
import { X } from "lucide-react";
import { api, normalizePayments } from "@/lib/api";
import type { Payment } from "@/lib/types";

type Props = { onClose: () => void; onSuccess: (payment: Payment) => void };
const ns = "urn:iso:std:iso:20022:tech:xsd:pacs.008.001.08";
const samples = [
  { label: "Unstructured address", amount: "125000", currency: "EUR", payment_state: "REJECTED_PRE_SETTLEMENT", raw_xml: `<?xml version="1.0" encoding="UTF-8"?>\n<Document xmlns="${ns}"><FIToFICstmrCdtTrf><CdtTrfTxInf><PmtId><UETR>aa000001-0000-4000-8000-000000000001</UETR></PmtId><IntrBkSttlmAmt Ccy="EUR">125000</IntrBkSttlmAmt><Cdtr><Nm>Meridian Components</Nm><PstlAdr><StrtNm>Berliner Strasse 12</StrtNm></PstlAdr></Cdtr></CdtTrfTxInf></FIToFICstmrCdtTrf></Document>` },
  { label: "Truncated BIC", amount: "87500", currency: "USD", payment_state: "REJECTED_PRE_SETTLEMENT", raw_xml: `<?xml version="1.0" encoding="UTF-8"?>\n<Document xmlns="${ns}"><FIToFICstmrCdtTrf><CdtTrfTxInf><PmtId><UETR>aa000002-0000-4000-8000-000000000002</UETR></PmtId><IntrBkSttlmAmt Ccy="USD">87500</IntrBkSttlmAmt><Cdtr><Nm>Northshore Trading</Nm></Cdtr><CdtrAgt><FinInstnId><BICFI>NTHSUS33XXX</BICFI></FinInstnId></CdtrAgt></CdtTrfTxInf></FIToFICstmrCdtTrf></Document>` },
  { label: "Settled wire safety block", amount: "2400000", currency: "EUR", payment_state: "SETTLED", raw_xml: `<?xml version="1.0" encoding="UTF-8"?>\n<Document xmlns="${ns}"><FIToFICstmrCdtTrf><CdtTrfTxInf><PmtId><UETR>aa000003-0000-4000-8000-000000000003</UETR></PmtId><IntrBkSttlmAmt Ccy="EUR">2400000</IntrBkSttlmAmt><Cdtr><Nm>Example Beneficiary</Nm></Cdtr></CdtTrfTxInf></FIToFICstmrCdtTrf></Document>` },
] as const;

export default function IngestModal({ onClose, onSuccess }: Props) {
  const [msgType, setMsgType] = useState("pacs.008.001.08");
  const [paymentState, setPaymentState] = useState("REJECTED_PRE_SETTLEMENT");
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState("EUR");
  const [rawXml, setRawXml] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = (sample: typeof samples[number]) => { setMsgType("pacs.008.001.08"); setPaymentState(sample.payment_state); setAmount(sample.amount); setCurrency(sample.currency); setRawXml(sample.raw_xml); setError(""); };
  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setBusy(true); setError("");
    try { const result = await api<unknown>("/api/exceptions/ingest", { method: "POST", body: JSON.stringify({ msg_type: msgType, payment_state: paymentState, amount: Number(amount), currency: currency.toUpperCase(), raw_xml: rawXml }) }); const payment = normalizePayments([result])[0]; if (!payment) throw new Error("The API returned no payment record."); onSuccess(payment); }
    catch (cause) { setError(cause instanceof Error ? cause.message.replace(/^\s*\{.*\}\s*$/, "API rejected the XML or payment fields. Check the inputs and try again.") : "Ingestion failed. Check the API connection and try again."); }
    finally { setBusy(false); }
  };
  return <div className="modal-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}><section className="ingest-modal" role="dialog" aria-modal="true" aria-labelledby="ingest-title"><header><div><div className="section-kicker">LIVE PIPELINE · 8 STAGES</div><h2 id="ingest-title">Ingest payment XML</h2><p>Submit a message for classification, safety checks, and repair review.</p></div><button type="button" className="icon-button" aria-label="Close ingest dialog" onClick={onClose}><X size={16}/></button></header><div className="sample-row"><span>LOAD SAMPLE</span>{samples.map(sample=><button key={sample.label} type="button" className="outline-button" onClick={()=>load(sample)}>+ {sample.label}</button>)}</div><form onSubmit={submit}><div className="ingest-fields"><label>Message type<select value={msgType} onChange={event=>setMsgType(event.target.value)}><option>pacs.008.001.08</option><option>pain.001.001.09</option></select></label><label>Payment state<select value={paymentState} onChange={event=>setPaymentState(event.target.value)}><option>REJECTED_PRE_SETTLEMENT</option><option>SETTLED</option><option>UNKNOWN</option></select></label><label>Amount<input required type="number" min="0.01" step="0.01" value={amount} onChange={event=>setAmount(event.target.value)} placeholder="125000.00"/></label><label>Currency<input required minLength={3} maxLength={3} pattern="[A-Za-z]{3}" value={currency} onChange={event=>setCurrency(event.target.value.toUpperCase())} placeholder="EUR"/></label></div><label className="xml-input-label">Raw XML<textarea required minLength={20} value={rawXml} onChange={event=>setRawXml(event.target.value)} placeholder="Paste an ISO 20022 XML message…" spellCheck={false}/></label>{error&&<p className="ingest-error" role="alert">{error}</p>}<footer><button type="button" className="outline-button" onClick={onClose}>Cancel</button><button type="submit" className="approve-button" disabled={busy}>{busy?"Running pipeline…":"Run ingest pipeline"}</button></footer></form></section></div>;
}

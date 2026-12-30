# ABC Trading six-agent dataset

40 documents / 10 sources / 17 events / 36 evidence items / six risk dimensions.

## Event table

| Date | Subtype | Dimension | Evidence verdict |
|---|---|---|---|
| 2026-05-05 | money_laundering_flag | transaction | verified |
| 2026-06-10 | fraudulent_transaction | transaction | verified |
| 2026-07-10 | supply_chain_failure | operational | verified |
| 2026-07-20 | product_recall | reputation | partially_supported |
| 2026-08-15 | executive_misconduct | reputation | verified |
| 2026-08-20 | operational_disruption | operational | verified |
| 2026-09-05 | regulatory_investigation | legal_regulatory | verified |
| 2026-09-20 | negative_media | reputation | verified |
| 2026-10-05 | network_intrusion | cyber | verified |
| 2026-10-10 | credit_downgrade | financial | verified |
| 2026-11-15 | liquidity_crisis | financial | verified |
| 2026-11-20 | ransomware_attack | cyber | verified |
| 2026-12-15 | regulatory_fine | legal_regulatory | verified |
| 2026-12-18 | financial_distress | financial | contradicted |
| 2026-12-20 | lawsuit | legal_regulatory | verified |
| 2026-12-20 | data_breach | cyber | pending |
| 2026-12-22 | key_person_departure | operational | verified |

## Expected Agent 5 output

- risk_score: 73.33
- risk_level: PENDING_APPROVAL
- dimension_scores:
  - financial_risk: 60
  - legal_regulatory_risk: 90
  - reputation_risk: 75
  - operational_risk: 90
  - transaction_risk: 60
  - cyber_network_risk: 65
- evidence_confidence: 0.5772 (LIMITED)

## Expected Agent 6 output

- overall_impact_level: CRITICAL
- overall_confidence: HIGH
- alerts: 5 HIGH-priority alerts
- manual review required: true

## Notes

The debt-default event is deliberately contradictory: Reuters / SCMP / FinanceAsia report a default, while HKEX says there was no default and points to liquidity pressure. B's Agent 4 preserves all sides and marks the event `contradicted`; the system does not silently pick a side.

The data-breach event has only a low-reliability source and remains `pending`. The product-recall event has only one mainstream source and remains `partially_supported`. These are deliberate examples of uncertainty handling.

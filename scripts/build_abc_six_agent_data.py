"""Build the ABC Trading six-agent demo dataset for CURisk.

The integrated system is unchanged; this writes a self-contained local dataset
and a matching C-side bank exposure profile.  The existing 星河 demo remains the
default, so the dataset can be activated without deleting the original fixtures.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(r"D:\1A个人\比赛\CURisk")
A_ROOT = ROOT / "agent1,2"
B_MOCK = ROOT / "agent 3,4" / "shared" / "mock_data" / "documents.json"
OUT_A = A_ROOT / "local_data" / "abc"
OUT_ROOT = ROOT / "local_data" / "abc"

SOURCE_MAP = {
    "Reuters": ("reuters", "Reuters", "news"),
    "South China Morning Post": ("scmp", "South China Morning Post", "news"),
    "FinanceAsia": ("financeasia", "FinanceAsia", "news"),
    "HKEX": ("hkex", "HKEX", "announcement"),
    "Market Rumor Blog": ("rumor_blog", "Market Rumor Blog", "other"),
    "Securities and Futures Commission": ("sfc", "Securities and Futures Commission", "regulator"),
    "TechNews Blog": ("technews", "TechNews Blog", "other"),
    "ABC Trading": ("abc_official", "ABC Trading", "announcement"),
    "The Standard": ("standard", "The Standard", "news"),
    "HK Business Daily": ("hkbd", "HK Business Daily", "news"),
}

# Additional ABC documents. Each new event has two independent sources except
# the deliberately low-evidence data-breach and product-recall events.
NEW_DOCS = [
    {
        "id": "ABC-LIQ-01",
        "source": "Reuters",
        "title": "ABC Trading warns of liquidity crisis as lenders pull credit lines",
        "content": "ABC Trading Limited warned that it faces a liquidity crisis after several lenders pulled credit lines. The company said it is in talks with advisers about a restructuring of its working capital facilities.",
        "date": "2026-11-15T09:00:00+08:00",
        "url": "https://www.reuters.com/business/abc-trading-liquidity-crisis-2026-11-15/",
    },
    {
        "id": "ABC-LIQ-02",
        "source": "South China Morning Post",
        "title": "ABC Trading warns of liquidity crisis as lenders pull credit lines",
        "content": "ABC Trading Limited is facing a liquidity crisis after banks withdrew credit lines, according to people familiar with the matter. The Hong Kong-based trading company is seeking a restructuring with its lenders.",
        "date": "2026-11-16T10:00:00+08:00",
        "url": "https://www.scmp.com/business/companies/article/abc-trading-liquidity-crisis",
    },
    {
        "id": "ABC-DOWN-01",
        "source": "FinanceAsia",
        "title": "Moody's downgraded ABC Trading on debt concerns",
        "content": "Moody's downgraded ABC Trading Limited to B2 from B1, citing debt and liquidity concerns. The agency said the outlook is negative.",
        "date": "2026-10-10T09:00:00+08:00",
        "url": "https://financeasia.example/abc-trading-downgrade-2026-10-10",
    },
    {
        "id": "ABC-DOWN-02",
        "source": "The Standard",
        "title": "Moody's downgraded ABC Trading on debt concerns",
        "content": "Moody's Investors Service cut ABC Trading Limited's credit rating, pointing to its debt burden and tightening liquidity. The rating remains under review.",
        "date": "2026-10-11T09:30:00+08:00",
        "url": "https://www.thestandard.com.hk/abc-trading-downgrade-2026-10-11",
    },
    {
        "id": "ABC-INV-01",
        "source": "Securities and Futures Commission",
        "title": "SFC opens investigation into ABC Trading disclosure",
        "content": "The Securities and Futures Commission has opened an investigation into ABC Trading Limited's disclosure practices. The regulator said the inquiry is ongoing.",
        "date": "2026-09-05T09:00:00+08:00",
        "url": "https://www.sfc.hk/en/news/abc-trading-investigation-2026-09-05",
    },
    {
        "id": "ABC-INV-02",
        "source": "Reuters",
        "title": "SFC opens investigation into ABC Trading disclosure",
        "content": "Hong Kong's securities regulator opened an investigation into ABC Trading Limited's disclosure practices, according to a filing. The company said it is cooperating.",
        "date": "2026-09-06T10:00:00+08:00",
        "url": "https://www.reuters.com/business/abc-trading-sfc-investigation-2026-09-06/",
    },
    {
        "id": "ABC-SHUT-01",
        "source": "Reuters",
        "title": "ABC Trading factory shutdown after fraud at contractor",
        "content": "ABC Trading Limited said a factory shutdown was forced by a fire and fraud at a contractor. Production has stopped while the company investigates.",
        "date": "2026-08-20T09:00:00+08:00",
        "url": "https://www.reuters.com/business/abc-trading-factory-shutdown-2026-08-20/",
    },
    {
        "id": "ABC-SHUT-02",
        "source": "South China Morning Post",
        "title": "ABC Trading factory shutdown after fraud at contractor",
        "content": "ABC Trading Limited has halted production at one factory after a fraud at a contractor and a related fire. The shutdown is expected to last several weeks.",
        "date": "2026-08-21T09:00:00+08:00",
        "url": "https://www.scmp.com/business/companies/article/abc-trading-factory-shutdown",
    },
    {
        "id": "ABC-SUPP-01",
        "source": "FinanceAsia",
        "title": "ABC Trading supply chain disruption after fraud at supplier",
        "content": "ABC Trading Limited reported a supply chain disruption after a fraud at a supplier. Deliveries of key components were delayed.",
        "date": "2026-07-10T09:00:00+08:00",
        "url": "https://financeasia.example/abc-trading-supply-chain-disruption-2026-07-10",
    },
    {
        "id": "ABC-SUPP-02",
        "source": "The Standard",
        "title": "ABC Trading supply chain disruption after fraud at supplier",
        "content": "A fraud at a supplier has disrupted ABC Trading Limited's supply chain, according to the company. Several deliveries have been delayed.",
        "date": "2026-07-11T09:00:00+08:00",
        "url": "https://www.thestandard.com.hk/abc-trading-supply-chain-disruption-2026-07-11",
    },
    {
        "id": "ABC-RANS-01",
        "source": "Reuters",
        "title": "ABC Trading hit by ransomware attack",
        "content": "ABC Trading Limited said a ransomware attack disrupted its systems and may have exposed customer data. The company is investigating the incident.",
        "date": "2026-11-20T09:00:00+08:00",
        "url": "https://www.reuters.com/business/abc-trading-ransomware-2026-11-20/",
    },
    {
        "id": "ABC-RANS-02",
        "source": "South China Morning Post",
        "title": "ABC Trading hit by ransomware attack",
        "content": "A ransomware attack on ABC Trading Limited has affected its internal systems, the company said. Customer records may have been exposed.",
        "date": "2026-11-21T09:00:00+08:00",
        "url": "https://www.scmp.com/business/companies/article/abc-trading-ransomware",
    },
    {
        "id": "ABC-NET-01",
        "source": "FinanceAsia",
        "title": "ABC Trading hacked in network intrusion",
        "content": "ABC Trading Limited reported that hackers accessed internal systems in a network intrusion. The company said customer data may have been compromised.",
        "date": "2026-10-05T09:00:00+08:00",
        "url": "https://financeasia.example/abc-trading-network-intrusion-2026-10-05",
    },
    {
        "id": "ABC-NET-02",
        "source": "The Standard",
        "title": "ABC Trading hacked in network intrusion",
        "content": "A network intrusion at ABC Trading Limited allowed hackers to access internal systems, the company said. An investigation is underway.",
        "date": "2026-10-06T09:00:00+08:00",
        "url": "https://www.thestandard.com.hk/abc-trading-network-intrusion-2026-10-06",
    },
    {
        "id": "ABC-NEG-01",
        "source": "Reuters",
        "title": "ABC Trading faces boycott after fraud allegations",
        "content": "Consumer groups called for a boycott of ABC Trading Limited after fraud allegations. The company denied wrongdoing.",
        "date": "2026-09-20T09:00:00+08:00",
        "url": "https://www.reuters.com/business/abc-trading-boycott-fraud-2026-09-20/",
    },
    {
        "id": "ABC-NEG-02",
        "source": "The Standard",
        "title": "ABC Trading faces boycott after fraud allegations",
        "content": "A consumer boycott of ABC Trading Limited has gained support after fraud allegations surfaced. The company said it is reviewing the claims.",
        "date": "2026-09-21T09:00:00+08:00",
        "url": "https://www.thestandard.com.hk/abc-trading-boycott-fraud-2026-09-21",
    },
    {
        "id": "ABC-MIS-01",
        "source": "South China Morning Post",
        "title": "ABC Trading faces boycott over executive misconduct and fraud",
        "content": "ABC Trading Limited faced a boycott after allegations of executive misconduct and fraud. The company's board has opened a review.",
        "date": "2026-08-15T09:00:00+08:00",
        "url": "https://www.scmp.com/business/companies/article/abc-trading-executive-misconduct",
    },
    {
        "id": "ABC-MIS-02",
        "source": "FinanceAsia",
        "title": "ABC Trading faces boycott over executive misconduct and fraud",
        "content": "A boycott of ABC Trading Limited followed claims of executive misconduct and fraud, according to consumer groups. The company said it is cooperating with a review.",
        "date": "2026-08-16T09:00:00+08:00",
        "url": "https://financeasia.example/abc-trading-executive-misconduct-2026-08-16",
    },
    {
        "id": "ABC-REC-01",
        "source": "Reuters",
        "title": "ABC Trading faces boycott after product recall and fraud",
        "content": "ABC Trading Limited faced a boycott after recalling products linked to a fraud review. The company said the recall affects two product lines.",
        "date": "2026-07-20T09:00:00+08:00",
        "url": "https://www.reuters.com/business/abc-trading-product-recall-2026-07-20/",
    },
    {
        "id": "ABC-FRAUD-01",
        "source": "The Standard",
        "title": "ABC Trading accused of fraud in a transaction",
        "content": "ABC Trading Limited was accused of fraud in a transaction by a counterparty. The company said the claims are without merit.",
        "date": "2026-06-10T09:00:00+08:00",
        "url": "https://www.thestandard.com.hk/abc-trading-fraudulent-transactions-2026-06-10",
    },
    {
        "id": "ABC-FRAUD-02",
        "source": "South China Morning Post",
        "title": "ABC Trading accused of fraud in a transaction",
        "content": "A counterparty has accused ABC Trading Limited of fraud in a transaction. ABC Trading said it is seeking legal advice.",
        "date": "2026-06-11T09:00:00+08:00",
        "url": "https://www.scmp.com/business/companies/article/abc-trading-fraudulent-transactions",
    },
    {
        "id": "ABC-MONEY-01",
        "source": "FinanceAsia",
        "title": "ABC Trading flagged for suspicious money laundering transactions and fraud",
        "content": "ABC Trading Limited was flagged for suspicious money laundering transactions and fraud, according to a compliance filing. The company said the review is ongoing.",
        "date": "2026-05-05T09:00:00+08:00",
        "url": "https://financeasia.example/abc-trading-money-laundering-2026-05-05",
    },
    {
        "id": "ABC-MONEY-02",
        "source": "Reuters",
        "title": "ABC Trading flagged for suspicious money laundering transactions and fraud",
        "content": "A compliance review flagged ABC Trading Limited for suspicious money laundering transactions and fraud, a source said. The company did not immediately comment.",
        "date": "2026-05-06T09:00:00+08:00",
        "url": "https://www.reuters.com/business/abc-trading-money-laundering-2026-05-06/",
    },
]


def main() -> None:
    OUT_A.mkdir(parents=True, exist_ok=True)
    (OUT_A / "feeds").mkdir(parents=True, exist_ok=True)
    OUT_ROOT.mkdir(parents=True, exist_ok=True)

    existing = json.loads(B_MOCK.read_text(encoding="utf-8"))
    docs = []
    for d in existing:
        if d["source"] == "XYZ Logistics":
            continue
        docs.append(
            {
                "source_item_id": d["document_id"],
                "url": d["url"],
                "title": d["title"],
                "content": d["content"],
                "published_at": d["published_at"],
                "language": "en",
                "source": d["source"],
            }
        )
    for d in NEW_DOCS:
        docs.append(
            {
                "source_item_id": d["id"],
                "url": d["url"],
                "title": d["title"],
                "content": d["content"],
                "published_at": d["date"],
                "language": "en",
                "source": d["source"],
            }
        )

    by_source: dict[str, list[dict]] = defaultdict(list)
    for d in docs:
        by_source[d["source"]].append(d)

    sources = []
    for source_name, (source_id, display_name, source_type) in SOURCE_MAP.items():
        feed_items = [
            {
                "source_item_id": d["source_item_id"],
                "url": d["url"],
                "title": d["title"],
                "content": d["content"],
                "published_at": d["published_at"],
                "language": d.get("language") or "en",
            }
            for d in by_source.get(source_name, [])
        ]
        feed_path = OUT_A / "feeds" / f"{source_id}.json"
        feed_path.write_text(
            json.dumps({"documents": feed_items}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        sources.append(
            {
                "source_id": source_id,
                "source_name": display_name,
                "source_type": source_type,
                "adapter": "fixture",
                "enabled": True,
                "schedule_seconds": 3600,
                "endpoint": f"local_data/abc/feeds/{source_id}.json",
                "config": {"synthetic": True},
            }
        )

    (OUT_A / "sources.json").write_text(
        json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUT_A / "watch_profiles.json").write_text(
        json.dumps(
            [
                {
                    "target_id": "target_abc",
                    "label": "ABC Trading 风险监测目标",
                    "company_names": [
                        "ABC Trading Limited",
                        "ABC Trading Ltd.",
                        "ABC Trading",
                    ],
                    "stock_codes": ["ABC.HK"],
                    "industry": "Trading and logistics",
                    "keywords_include": [
                        "default", "liquidity", "downgrade", "lawsuit", "SFC",
                        "investigation", "data breach", "ransomware", "hacker",
                        "director", "resign", "shutdown", "supply chain",
                        "recall", "boycott", "misconduct", "fraud",
                        "money laundering",
                    ],
                    "keywords_exclude": ["annual general meeting", "new office"],
                    "source_ids": [source_id for source_id, *_ in SOURCE_MAP.values()],
                    "schedule_seconds": 3600,
                    "active": True,
                }
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (OUT_A / "entities.json").write_text(
        json.dumps(
            [
                {
                    "entity_id": "ENT-ABC",
                    "entity_kind": "company",
                    "company_name": "ABC Trading Limited",
                    "aliases": [
                        {"name": "ABC Trading", "alias_type": "short_name", "is_confirmed": True, "source": "mock"},
                        {"name": "ABC Trading Ltd.", "alias_type": "short_name", "is_confirmed": True, "source": "mock"},
                    ],
                    "identifiers": [
                        {"identifier_type": "stock_code", "value": "ABC.HK", "exchange": "HKEX", "is_primary": True},
                        {"identifier_type": "uscc", "value": "MOCKABC000000001", "is_primary": True},
                    ],
                    "registration": {
                        "address": "Unit 2801, Harbour Centre, 25 Harbour Road, Wan Chai, Hong Kong",
                        "industry": "Trading and logistics",
                        "province": "Hong Kong",
                    },
                    "status": "active",
                },
                {
                    "entity_id": "ENT-ABC-CAYMAN",
                    "entity_kind": "company",
                    "company_name": "ABC Trading (Cayman) Limited",
                    "aliases": [],
                    "identifiers": [],
                    "registration": {"industry": "Holding company", "province": "Cayman Islands"},
                    "status": "active",
                },
                {
                    "entity_id": "ENT-XYZ",
                    "entity_kind": "company",
                    "company_name": "XYZ Logistics Limited",
                    "aliases": [{"name": "XYZ Logistics", "alias_type": "short_name", "is_confirmed": True, "source": "mock"}],
                    "identifiers": [],
                    "registration": {"industry": "Logistics", "province": "Hong Kong"},
                    "status": "active",
                },
                {
                    "entity_id": "ENT-LISA",
                    "entity_kind": "person",
                    "company_name": "Lisa Chan",
                    "aliases": [],
                    "identifiers": [],
                    "registration": {"role": "Finance director"},
                    "status": "active",
                },
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (OUT_A / "relationships.json").write_text(
        json.dumps(
            [
                {
                    "relationship_id": "rel_abc_supplier_001",
                    "source_entity_id": "ENT-XYZ",
                    "target_entity_id": "ENT-ABC",
                    "relationship_type": "supplier_of",
                    "ownership_pct": None,
                    "valid_from": "2024-01-01T00:00:00+00:00",
                    "valid_to": None,
                    "confidence": 0.8,
                    "evidence": [
                        {
                            "document_id": None,
                            "revision_id": None,
                            "source_url": "https://example.invalid/relationships/abc-supplier",
                            "quote": "XYZ Logistics Limited supplies ABC Trading Limited.",
                        }
                    ],
                    "extraction_method": "manual_seed",
                    "review_status": "accepted",
                },
                {
                    "relationship_id": "rel_abc_director_001",
                    "source_entity_id": "ENT-LISA",
                    "target_entity_id": "ENT-ABC",
                    "relationship_type": "director_of",
                    "ownership_pct": None,
                    "valid_from": "2023-01-01T00:00:00+00:00",
                    "valid_to": None,
                    "confidence": 0.9,
                    "evidence": [
                        {
                            "document_id": None,
                            "revision_id": None,
                            "source_url": "https://example.invalid/relationships/abc-director",
                            "quote": "Lisa Chan is finance director of ABC Trading Limited.",
                        }
                    ],
                    "extraction_method": "manual_seed",
                    "review_status": "accepted",
                },
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (OUT_ROOT / "entity_map.json").write_text(
        json.dumps(
            [
                {
                    "c_entity_id": "ENT-ABC",
                    "a_entity_id": "ENT-ABC",
                    "company_name": "ABC Trading Limited",
                    "aliases": ["ABC Trading", "ABC Trading Ltd."],
                }
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (OUT_ROOT / "c_exposure.json").write_text(
        json.dumps(
            {
                "target": {
                    "company_name": "ABC Trading Limited",
                    "entity_id": "ENT-ABC",
                    "aliases": ["ABC Trading", "ABC Trading Ltd."],
                    "keywords": ["default", "liquidity", "lawsuit", "SFC", "data breach", "fraud"],
                    "industry": "Trading and logistics",
                },
                "relationship": {
                    "relationship_manager": "Grace Wong",
                    "segment": "Corporate Banking",
                    "industry": "Trading and Logistics",
                    "monitoring_objective": "Post-loan monitoring for working capital and trade finance facilities",
                    "business_context": "ABC Trading Limited is a mid-sized Hong Kong trading company with a USD 9.5m credit relationship. Monitoring focuses on liquidity, litigation, regulatory and cyber events.",
                    "relationship_since": "2022-03-01",
                    "related_parties": ["XYZ Logistics Limited", "Lisa Chan"],
                    "notes": "Synthetic demonstration relationship; not a real bank customer.",
                },
                "facilities": [
                    {
                        "facility_type": "TERM_LOAN",
                        "limit_amount": 10000000,
                        "outstanding_amount": 8000000,
                        "currency": "USD",
                        "maturity_date": "2027-02-28",
                        "next_payment_date": "2027-01-15",
                        "next_payment_amount": 1000000,
                        "repayment_frequency": "QUARTERLY",
                        "collateral_value": 2000000,
                        "collateral_description": "Receivables and inventory",
                        "guarantee_value": 500000,
                        "guarantor": "Lisa Chan",
                        "status": "ACTIVE",
                        "notes": "Synthetic demo facility.",
                    },
                    {
                        "facility_type": "REVOLVING_CREDIT",
                        "limit_amount": 3000000,
                        "outstanding_amount": 1500000,
                        "currency": "USD",
                        "maturity_date": "2027-06-30",
                        "next_payment_date": "2027-02-01",
                        "next_payment_amount": 300000,
                        "repayment_frequency": "MONTHLY",
                        "collateral_value": 0,
                        "collateral_description": "",
                        "guarantee_value": 0,
                        "guarantor": "",
                        "status": "ACTIVE",
                        "notes": "Synthetic demo facility.",
                    },
                ],
                "transactions": [
                    {
                        "relationship_type": "PAYMENTS_AND_SETTLEMENTS",
                        "description": "Primary payments and settlement account",
                        "criticality": "HIGH",
                        "monthly_volume": 3500000,
                        "currency": "USD",
                        "notes": "Synthetic demo relationship.",
                    },
                    {
                        "relationship_type": "TRADE_FINANCE",
                        "description": "Letters of credit and trade finance",
                        "criticality": "MEDIUM",
                        "monthly_volume": 2000000,
                        "currency": "USD",
                        "notes": "Synthetic demo relationship.",
                    },
                    {
                        "relationship_type": "CASH_MANAGEMENT",
                        "description": "Corporate cash management",
                        "criticality": "LOW",
                        "monthly_volume": 800000,
                        "currency": "USD",
                        "notes": "Synthetic demo relationship.",
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("wrote", len(docs), "documents to", OUT_A)
    print("sources:", len(sources), "with docs:", {k: len(v) for k, v in by_source.items()})
    print("entity map and exposure to", OUT_ROOT)


if __name__ == "__main__":
    main()

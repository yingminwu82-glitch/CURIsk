"""Validate B's mapped output against C's frozen Agent 5 input schemas.

Usage:
    python scripts/check_c_contract.py --c-backend "C:\\path\\to\\Agent5,6\\backend"

The script loads C's ``schemas/corporate.py`` and ``services/severity.py``
directly from the given backend directory, then validates every mock event and
evidence row produced by B.  It does not modify C's code or database.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--c-backend", required=True)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))

    from member_b.adapters.to_c import to_c_payloads
    from member_b.agents.event_detection.service import EventDetectionService
    from member_b.agents.evidence_verification.service import (
        EvidenceVerificationService,
    )
    from member_b.llm import MockLLMClient
    from shared.schemas.models import Document

    c_backend = Path(args.c_backend)
    corporate = load_module(
        "c_corporate", c_backend / "app/agents/agent5/schemas/corporate.py"
    )
    severity = load_module(
        "c_severity", c_backend / "app/agents/agent5/services/severity.py"
    )

    documents = [
        Document.model_validate(item)
        for item in json.loads(
            (root / "shared" / "mock_data" / "documents.json").read_text(
                encoding="utf-8"
            )
        )
    ]
    detection = EventDetectionService(llm=MockLLMClient()).detect(documents)
    verifier = EvidenceVerificationService()

    event_count = 0
    evidence_count = 0
    for event in detection.events:
        result = verifier.verify(event, documents)
        payloads = to_c_payloads(event, result)
        for event_payload in payloads["events"]:
            parsed_event = corporate.RiskEventInput.model_validate(event_payload)
            mapped_dimension = severity.event_dimension(parsed_event.event_type)
            if mapped_dimension != event.dimension_id.value:
                raise AssertionError(
                    f"dimension mismatch for {event.event_id}: "
                    f"{mapped_dimension} != {event.dimension_id.value}"
                )
            event_count += 1
        for evidence_payload in payloads["evidence"]:
            corporate.EvidenceInput.model_validate(evidence_payload)
            evidence_count += 1

    print(
        f"C contract OK: {event_count} events, {evidence_count} evidence rows "
        f"validated against {corporate.__file__}"
    )


if __name__ == "__main__":
    main()

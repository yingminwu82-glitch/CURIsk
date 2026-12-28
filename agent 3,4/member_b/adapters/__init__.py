"""Adapters between Member B and the A/C services.

These modules do not import A's or C's code.  They accept plain dictionaries
(the JSON returned by their APIs) so B can run independently and the team can
later decide whether C calls B over HTTP or imports the adapter.
"""

from .from_a import document_from_a, documents_from_a
from .to_c import to_c_event, to_c_evidence, to_c_payloads

__all__ = [
    "document_from_a",
    "documents_from_a",
    "to_c_event",
    "to_c_evidence",
    "to_c_payloads",
]

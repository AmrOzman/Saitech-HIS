from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ParsedObservation:
    """Single measurement extracted from a medical analyzer message."""

    device_test_code: str
    value: str
    unit: str | None = None
    device_flag: str | None = None


@dataclass(slots=True)
class ParsedMessage:
    """Normalized observation bundle keyed by sample barcode / LabNo."""

    sample_id: str
    protocol: str
    observations: list[ParsedObservation]
    raw_payload: str
    instrument_id: str | None = None
    message_control_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class ProtocolParser(ABC):
    """Abstract base class for LIS medical device protocol parsers."""

    protocol_name: str

    @abstractmethod
    def parse(self, raw_data: bytes | str) -> list[ParsedMessage]:
        """Parse raw frame(s) into normalized ParsedMessage records."""

    def build_ack(self, parsed_messages: list[ParsedMessage], *, accepted: bool = True) -> bytes | None:
        """Build an optional protocol-level acknowledgment frame."""
        return None

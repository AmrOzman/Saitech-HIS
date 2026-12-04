from __future__ import annotations

from app.lis_worker.parsers.astm import AstmE1394Parser
from app.lis_worker.parsers.base import ProtocolParser
from app.lis_worker.parsers.custom_analyzers import (
    EMD22Parser,
    MindrayBC3000Parser,
    MindrayBS200Parser,
    SysmexXP300Parser,
    ZybioZ3Parser,
)
from app.lis_worker.parsers.hl7 import HL7v2Parser

_PARSER_MAP: dict[str, type[ProtocolParser]] = {
    "HL7_MLLP": HL7v2Parser,
    "ASTM_E1394": AstmE1394Parser,
    "SYSMEX_XP": SysmexXP300Parser,
    "MINDRAY_BC3000": MindrayBC3000Parser,
    "MINDRAY_BS200": MindrayBS200Parser,
    "ZYBIO_Z3": ZybioZ3Parser,
    "EMD22": EMD22Parser,
}


def get_parser(protocol: str) -> ProtocolParser:
    """Return an instantiated parser for the analyzer's configured protocol."""
    cls = _PARSER_MAP.get(protocol)
    if cls is None:
        raise ValueError(f"Unsupported analyzer protocol: {protocol}")
    return cls()

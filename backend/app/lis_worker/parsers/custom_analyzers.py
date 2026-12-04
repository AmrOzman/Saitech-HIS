from __future__ import annotations

import re

from app.lis_worker.parsers.astm import AstmE1394Parser
from app.lis_worker.parsers.base import ParsedMessage, ParsedObservation, ProtocolParser
from app.lis_worker.parsers.hl7 import HL7v2Parser


def _strip_stx_etx(raw_data: bytes | str) -> str:
    text = raw_data.decode("utf-8", errors="replace") if isinstance(raw_data, bytes) else raw_data
    return text.replace("\x02", "").replace("\x03", "").strip()


class SysmexXP300Parser(ProtocolParser):
    """Parser for Sysmex XP-300 Hematology Analyzer.

    Supports both Sysmex DP-1/D1U fixed-width serial/TCP frames and standard ASTM fallback.
    D1U format example: `D1U...<12-char sample ID><5-digit WBC*10><5-digit RBC*100>...`
    and delimited/key-value serial output (`ID=LAB-000001;WBC=7.5;RBC=4.85;HGB=14.2;PLT=240`).
    """

    protocol_name = "SYSMEX_XP"

    # Standard XP-300 20-parameter sequence in D2U fixed-width stream (4-char or 5-char scaled ints)
    _XP_PARAMS: list[tuple[str, float, str]] = [
        ("WBC", 0.1, "10^3/uL"),
        ("RBC", 0.01, "10^6/uL"),
        ("HGB", 0.1, "g/dL"),
        ("HCT", 0.1, "%"),
        ("MCV", 0.1, "fL"),
        ("MCH", 0.1, "pg"),
        ("MCHC", 0.1, "g/dL"),
        ("PLT", 1.0, "10^3/uL"),
        ("LYM%", 0.1, "%"),
        ("MXD%", 0.1, "%"),
        ("NEUT%", 0.1, "%"),
    ]

    def parse(self, raw_data: bytes | str) -> list[ParsedMessage]:
        text = _strip_stx_etx(raw_data)
        if not text:
            return []

        # 1. ASTM fallback if XP-300 is configured in ASTM mode
        if text.startswith("H|") or "\rH|" in text or "\nH|" in text:
            msgs = AstmE1394Parser().parse(raw_data)
            for m in msgs:
                m.protocol = self.protocol_name
            return msgs

        # 2. Classic Sysmex D1U / D2U fixed-width frame (starts with D1U or D2U)
        if text.startswith(("D1U", "D2U")) and len(text) >= 40:
            # Header: D1U(3) + Date(8) + Time(4) + SampleNo(15) + Data...
            sample_id = text[15:30].strip().lstrip("0") or text[15:30].strip()
            body = text[30:]
            observations: list[ParsedObservation] = []
            idx = 0
            for code, scale, unit in self._XP_PARAMS:
                chunk = body[idx : idx + 5].strip()
                idx += 5
                if not chunk or not chunk.isdigit():
                    continue
                val = round(int(chunk) * scale, 2)
                observations.append(
                    ParsedObservation(device_test_code=code, value=str(val), unit=unit)
                )
            if sample_id and observations:
                return [
                    ParsedMessage(
                        sample_id=sample_id,
                        protocol=self.protocol_name,
                        observations=observations,
                        raw_payload=text,
                        instrument_id="Sysmex XP-300",
                    )
                ]

        # 3. Delimited key=value format (`ID:LAB-000001|WBC:6.4|...`)
        return _parse_kv_message(text, protocol=self.protocol_name, instrument="Sysmex XP-300")


class MindrayBC3000Parser(ProtocolParser):
    """Parser for Mindray BC-3000 Plus Hematology Analyzer (HL7 or Mindray ^/KV frame)."""

    protocol_name = "MINDRAY_BC3000"

    def parse(self, raw_data: bytes | str) -> list[ParsedMessage]:
        text = _strip_stx_etx(raw_data)
        if not text:
            return []

        if "MSH|" in text:
            msgs = HL7v2Parser().parse(raw_data)
            for m in msgs:
                m.protocol = self.protocol_name
            return msgs

        # Mindray BC-3000 legacy caret/comma delimited or KV stream
        return _parse_kv_message(
            text, protocol=self.protocol_name, instrument="Mindray BC-3000 Plus"
        )


class MindrayBS200Parser(ProtocolParser):
    """Parser for Mindray BS-200 Clinical Chemistry Analyzer (HL7 or pipe/KV chemistry frame)."""

    protocol_name = "MINDRAY_BS200"

    def parse(self, raw_data: bytes | str) -> list[ParsedMessage]:
        text = _strip_stx_etx(raw_data)
        if not text:
            return []

        if "MSH|" in text:
            msgs = HL7v2Parser().parse(raw_data)
            for m in msgs:
                m.protocol = self.protocol_name
            return msgs

        return _parse_kv_message(text, protocol=self.protocol_name, instrument="Mindray BS-200")


class ZybioZ3Parser(ProtocolParser):
    """Parser for Zybio Z3 Hematology Analyzer (HL7 ORU^R01 or Zybio delimited ASCII)."""

    protocol_name = "ZYBIO_Z3"

    def parse(self, raw_data: bytes | str) -> list[ParsedMessage]:
        text = _strip_stx_etx(raw_data)
        if not text:
            return []

        if "MSH|" in text:
            msgs = HL7v2Parser().parse(raw_data)
            for m in msgs:
                m.protocol = self.protocol_name
            return msgs

        return _parse_kv_message(text, protocol=self.protocol_name, instrument="Zybio Z3")


class EMD22Parser(ProtocolParser):
    """Parser for EMD22 Analyzer (CSV / key-value ASCII serial/TCP lines)."""

    protocol_name = "EMD22"

    def parse(self, raw_data: bytes | str) -> list[ParsedMessage]:
        text = _strip_stx_etx(raw_data)
        if not text:
            return []

        # CSV multi-line format: SAMPLE_ID,TEST_CODE,VALUE[,UNIT]
        lines = [ln.strip() for ln in text.replace("\r", "\n").split("\n") if ln.strip()]
        if lines and "," in lines[0] and "=" not in lines[0] and ":" not in lines[0]:
            grouped: dict[str, list[ParsedObservation]] = {}
            for ln in lines:
                parts = [p.strip() for p in ln.split(",")]
                if len(parts) < 3:
                    continue
                sample_id, code, value = parts[0], parts[1], parts[2]
                unit = parts[3] if len(parts) > 3 and parts[3] else None
                if sample_id and code and value:
                    grouped.setdefault(sample_id, []).append(
                        ParsedObservation(device_test_code=code, value=value, unit=unit)
                    )
            return [
                ParsedMessage(
                    sample_id=sid,
                    protocol=self.protocol_name,
                    observations=obs,
                    raw_payload=text,
                    instrument_id="EMD22",
                )
                for sid, obs in grouped.items()
            ]

        return _parse_kv_message(text, protocol=self.protocol_name, instrument="EMD22")


def _parse_kv_message(text: str, *, protocol: str, instrument: str) -> list[ParsedMessage]:
    """Parse flexible delimited key-value analyzer telemetry (`ID=LAB-000001;WBC=6.5;...`)."""
    tokens = [t.strip() for t in re.split(r"[;\r\n|]+", text) if t.strip()]
    sample_id: str | None = None
    observations: list[ParsedObservation] = []

    for tok in tokens:
        if "=" in tok:
            key, val = tok.split("=", 1)
        elif ":" in tok:
            key, val = tok.split(":", 1)
        else:
            continue

        k_clean = key.strip()
        v_clean = val.strip()
        if not k_clean or not v_clean:
            continue

        if k_clean.upper() in {"ID", "SAMPLE", "SAMPLE_ID", "SID", "LABNO", "BARCODE"}:
            sample_id = v_clean
            continue

        # Optional unit inside value: "6.5 10^3/uL" or "6.5^10^3/uL"
        parts = v_clean.split()
        val_only = parts[0]
        unit = parts[1] if len(parts) > 1 else None
        observations.append(
            ParsedObservation(device_test_code=k_clean, value=val_only, unit=unit)
        )

    if sample_id and observations:
        return [
            ParsedMessage(
                sample_id=sample_id,
                protocol=protocol,
                observations=observations,
                raw_payload=text,
                instrument_id=instrument,
            )
        ]
    return []

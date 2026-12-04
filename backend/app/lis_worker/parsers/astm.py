from __future__ import annotations

from app.lis_worker.parsers.base import ParsedMessage, ParsedObservation, ProtocolParser

ENQ = b"\x05"
ACK = b"\x06"
NAK = b"\x15"
EOT = b"\x04"
STX = b"\x02"
ETX = b"\x03"
ETB = b"\x17"
CR = b"\x0d"
LF = b"\x0a"


def compute_astm_checksum(frame_body_with_terminator: bytes) -> str:
    """Compute ASTM E1381 mod-256 checksum (bytes after STX up to & including ETX/ETB)."""
    total = sum(frame_body_with_terminator) % 256
    return f"{total:02X}"


def unwrap_astm_frames(raw: bytes) -> str:
    """Strip ASTM E1381 framing bytes (ENQ/EOT/STX/frame#/ETX/ETB/checksum) into ASCII records."""
    if STX not in raw:
        # Already unwrapped plain ASTM lines
        return raw.decode("utf-8", errors="replace")

    records: list[str] = []
    pos = 0
    while pos < len(raw):
        stx_idx = raw.find(STX, pos)
        if stx_idx == -1:
            break
        end_idx = -1
        for candidate in (ETX, ETB):
            idx = raw.find(candidate, stx_idx + 1)
            if idx != -1 and (end_idx == -1 or idx < end_idx):
                end_idx = idx
        if end_idx == -1:
            break

        # Frame body starts after STX; first byte is frame number (1..7/0)
        frame_body = raw[stx_idx + 1 : end_idx + 1]
        # Verify checksum if present (2 hex chars right after ETX/ETB)
        if end_idx + 3 <= len(raw):
            provided_cs = raw[end_idx + 1 : end_idx + 3].decode("ascii", errors="ignore").upper()
            expected_cs = compute_astm_checksum(frame_body)
            if provided_cs.isalnum() and len(provided_cs) == 2 and provided_cs != expected_cs:
                raise ValueError(
                    f"ASTM checksum mismatch: expected {expected_cs}, got {provided_cs}"
                )

        # Strip frame number byte & trailing ETX/ETB
        content = frame_body[1:-1].decode("utf-8", errors="replace")
        records.append(content)
        pos = end_idx + 3

    return "".join(records)


class AstmE1394Parser(ProtocolParser):
    """ASTM E1394-97 parser supporting Sysmex XN-L, Cobas e411, and standard LIS2-A2 devices."""

    protocol_name = "ASTM_E1394"

    def parse(self, raw_data: bytes | str) -> list[ParsedMessage]:
        raw_bytes = raw_data if isinstance(raw_data, bytes) else raw_data.encode("utf-8")
        text = unwrap_astm_frames(raw_bytes)
        lines = [line.strip() for line in text.replace("\n", "\r").split("\r") if line.strip()]

        parsed: list[ParsedMessage] = []
        instrument_id: str | None = None
        current_sample_id: str | None = None
        observations: list[ParsedObservation] = []

        for line in lines:
            fields = line.split("|")
            rec_type = fields[0][:1].upper()

            if rec_type == "H":
                instrument_id = fields[4] if len(fields) > 4 else None
            elif rec_type == "O":
                # Flush previous order if any
                if current_sample_id and observations:
                    parsed.append(
                        ParsedMessage(
                            sample_id=current_sample_id,
                            protocol=self.protocol_name,
                            observations=observations,
                            raw_payload=text,
                            instrument_id=instrument_id,
                        )
                    )
                    observations = []

                # Sample ID usually in O.2 (Specimen ID) or O.3 (Instrument Specimen ID)
                spec_id = fields[2].split("^")[0].strip() if len(fields) > 2 else ""
                inst_spec = fields[3].split("^")[0].strip() if len(fields) > 3 else ""
                current_sample_id = spec_id or inst_spec or None
            elif rec_type == "R":
                # R|<seq>|^^^WBC^1|<value>|<unit>|<range>|<flag>|...
                univ_id = fields[2] if len(fields) > 2 else ""
                parts = [p.strip() for p in univ_id.split("^") if p.strip()]
                test_code = parts[0] if parts else ""
                value = fields[3].strip() if len(fields) > 3 else ""
                unit = fields[4].strip() if len(fields) > 4 and fields[4].strip() else None
                flag = fields[6].strip() if len(fields) > 6 and fields[6].strip() else None
                if test_code and value != "":
                    observations.append(
                        ParsedObservation(
                            device_test_code=test_code,
                            value=value,
                            unit=unit,
                            device_flag=flag,
                        )
                    )
            elif rec_type == "L":
                if current_sample_id and observations:
                    parsed.append(
                        ParsedMessage(
                            sample_id=current_sample_id,
                            protocol=self.protocol_name,
                            observations=observations,
                            raw_payload=text,
                            instrument_id=instrument_id,
                        )
                    )
                    current_sample_id = None
                    observations = []

        if current_sample_id and observations:
            parsed.append(
                ParsedMessage(
                    sample_id=current_sample_id,
                    protocol=self.protocol_name,
                    observations=observations,
                    raw_payload=text,
                    instrument_id=instrument_id,
                )
            )
        return parsed

    def build_ack(self, parsed_messages: list[ParsedMessage], *, accepted: bool = True) -> bytes | None:
        return ACK if accepted else NAK

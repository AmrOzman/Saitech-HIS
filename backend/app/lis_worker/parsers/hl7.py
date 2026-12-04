from __future__ import annotations

from app.lis_worker.parsers.base import ParsedMessage, ParsedObservation, ProtocolParser

VT = b"\x0b"
FS = b"\x1c"
CR = b"\x0d"
MLLP_END = FS + CR


def strip_mllp(raw: bytes) -> list[str]:
    """Extract individual HL7 message payloads from MLLP-wrapped or plain byte buffers."""
    if VT in raw:
        messages: list[str] = []
        for chunk in raw.split(VT):
            if not chunk:
                continue
            payload = chunk.split(MLLP_END)[0].rstrip(b"\x1c\r\n")
            text = payload.decode("utf-8", errors="replace").strip()
            if text:
                messages.append(text)
        return messages
    text = raw.decode("utf-8", errors="replace").strip()
    return [text] if text else []


def wrap_mllp(hl7_text: str) -> bytes:
    """Wrap an HL7 string in MLLP framing."""
    return VT + hl7_text.encode("utf-8") + MLLP_END


class HL7v2Parser(ProtocolParser):
    """HL7 v2.x parser supporting ORU^R01 and OUL^R22 (Mindray BC-6800, MG2000, etc.)."""

    protocol_name = "HL7_MLLP"

    def parse(self, raw_data: bytes | str) -> list[ParsedMessage]:
        raw_bytes = raw_data if isinstance(raw_data, bytes) else raw_data.encode("utf-8")
        messages = strip_mllp(raw_bytes)
        parsed: list[ParsedMessage] = []

        for msg_text in messages:
            segments = [seg for seg in msg_text.replace("\n", "\r").split("\r") if seg.strip()]
            if not segments or not segments[0].startswith("MSH"):
                continue

            msh_line = segments[0]
            field_sep = msh_line[3] if len(msh_line) > 3 else "|"
            msh_fields = msh_line.split(field_sep)
            comp_sep = msh_fields[1][0] if len(msh_fields) > 1 and msh_fields[1] else "^"
            sending_app = msh_fields[2] if len(msh_fields) > 2 else None
            msg_type = msh_fields[8] if len(msh_fields) > 8 else "ORU^R01"
            msg_control_id = msh_fields[9] if len(msh_fields) > 9 else None

            current_sample_id: str | None = None
            observations: list[ParsedObservation] = []

            for seg in segments[1:]:
                fields = seg.split(field_sep)
                seg_name = fields[0]

                if seg_name == "SPM":
                    # OUL^R22 places Specimen ID in SPM-2 (or SPM-3)
                    spm2 = fields[2] if len(fields) > 2 else ""
                    cand = spm2.split(comp_sep)[0].strip()
                    if cand:
                        current_sample_id = cand
                elif seg_name == "OBR":
                    # ORU^R01 places Sample ID in OBR-2 (Placer) or OBR-3 (Filler)
                    obr2 = fields[2].split(comp_sep)[0].strip() if len(fields) > 2 else ""
                    obr3 = fields[3].split(comp_sep)[0].strip() if len(fields) > 3 else ""
                    cand = obr3 or obr2
                    if cand:
                        if current_sample_id and observations:
                            parsed.append(
                                ParsedMessage(
                                    sample_id=current_sample_id,
                                    protocol=self.protocol_name,
                                    observations=observations,
                                    raw_payload=msg_text,
                                    instrument_id=sending_app,
                                    message_control_id=msg_control_id,
                                    metadata={"message_type": msg_type},
                                )
                            )
                            observations = []
                        current_sample_id = cand
                elif seg_name == "OBX":
                    obx3 = fields[3] if len(fields) > 3 else ""
                    # OBX-3: Code^Description^CodingSystem — prefer component 1, fallback 2
                    parts = obx3.split(comp_sep)
                    test_code = (parts[0] or (parts[1] if len(parts) > 1 else "")).strip()
                    value = fields[5].strip() if len(fields) > 5 else ""
                    unit = fields[6].split(comp_sep)[0].strip() if len(fields) > 6 and fields[6] else None
                    flag = fields[8].strip() if len(fields) > 8 and fields[8] else None
                    if test_code and value != "":
                        observations.append(
                            ParsedObservation(
                                device_test_code=test_code,
                                value=value,
                                unit=unit,
                                device_flag=flag,
                            )
                        )

            if current_sample_id and observations:
                parsed.append(
                    ParsedMessage(
                        sample_id=current_sample_id,
                        protocol=self.protocol_name,
                        observations=observations,
                        raw_payload=msg_text,
                        instrument_id=sending_app,
                        message_control_id=msg_control_id,
                        metadata={"message_type": msg_type},
                    )
                )

        return parsed

    def build_ack(self, parsed_messages: list[ParsedMessage], *, accepted: bool = True) -> bytes | None:
        if not parsed_messages:
            return None
        msg = parsed_messages[0]
        ctrl = msg.message_control_id or "1"
        ack_code = "AA" if accepted else "AE"
        ack = f"MSH|^~\\&|SAITECH_LIS|HOSPITAL|{msg.instrument_id or 'ANALYZER'}||20260101000000||ACK^R01|{ctrl}|P|2.3.1\rMSA|{ack_code}|{ctrl}\r"
        return wrap_mllp(ack)

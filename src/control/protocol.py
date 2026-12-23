"""Versioned serial protocol with CRC16 checksum, sequence numbers, and ACK/NACK."""

from dataclasses import dataclass
from enum import Enum
import json
import zlib


PROTOCOL_VERSION = 1


class MsgType(str, Enum):
    ITEM_TRIGGER = "ITEM_TRIGGER"
    VERDICT = "VERDICT"
    HEARTBEAT = "HEARTBEAT"
    ACK = "ACK"
    NACK = "NACK"
    FAULT = "FAULT"
    ESTOP = "ESTOP"


@dataclass(frozen=True)
class SerialMessage:
    version: int
    msg_type: MsgType
    seq: int
    item_id: int
    payload: dict

    def encode(self) -> bytes:
        """Serialize message to newline-delimited JSON with CRC32-masked CRC16."""
        body = {
            "v": self.version,
            "t": self.msg_type.value,
            "seq": self.seq,
            "id": self.item_id,
            "p": self.payload,
        }
        raw = json.dumps(body, separators=(",", ":"), sort_keys=True)
        crc = zlib.crc32(raw.encode("utf-8")) & 0xFFFF
        frame = f"{raw}|{crc:04X}\n"
        return frame.encode("utf-8")

    @classmethod
    def decode(cls, line: bytes | str) -> "SerialMessage":
        """Parse and verify a framed serial message."""
        if isinstance(line, bytes):
            line = line.decode("utf-8", errors="strict")
        line = line.strip()
        if "|" not in line:
            raise ValueError("Malformed frame: missing checksum delimiter")
        raw, crc_hex = line.rsplit("|", 1)
        expected_crc = zlib.crc32(raw.encode("utf-8")) & 0xFFFF
        actual_crc = int(crc_hex, 16)
        if actual_crc != expected_crc:
            raise ValueError(f"Checksum mismatch: expected {expected_crc:04X}, got {actual_crc:04X}")
        data = json.loads(raw)
        if data.get("v") != PROTOCOL_VERSION:
            raise ValueError(f"Unsupported protocol version: {data.get('v')}")
        return cls(
            version=data["v"],
            msg_type=MsgType(data["t"]),
            seq=int(data["seq"]),
            item_id=int(data["id"]),
            payload=dict(data.get("p", {})),
        )

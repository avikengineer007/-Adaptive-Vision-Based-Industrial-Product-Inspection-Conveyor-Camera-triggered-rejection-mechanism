"""Host-side serial link with versioned framing, retries, and fail-closed fault handling."""

from typing import Protocol
from control.protocol import MsgType, PROTOCOL_VERSION, SerialMessage


class ByteTransport(Protocol):
    def write(self, data: bytes) -> int: ...
    def readline(self) -> bytes: ...
    def close(self) -> None: ...


class SerialLink:
    def __init__(self, transport: ByteTransport, max_retries: int = 2) -> None:
        self.transport = transport
        self.max_retries = max_retries
        self._seq = 1

    def send_verdict(self, item_id: int, verdict: str, reason: str) -> bool:
        """Send verdict with retries; returns False if link fails (fail-closed)."""
        msg = SerialMessage(
            version=PROTOCOL_VERSION,
            msg_type=MsgType.VERDICT,
            seq=self._seq,
            item_id=item_id,
            payload={"verdict": verdict, "reason": reason},
        )
        self._seq += 1
        raw = msg.encode()
        for _ in range(self.max_retries + 1):
            try:
                self.transport.write(raw)
                resp = self.transport.readline()
                if not resp:
                    continue
                ack = SerialMessage.decode(resp)
                if ack.msg_type == MsgType.ACK and ack.item_id == item_id:
                    return True
            except Exception:
                continue
        return False

    def send_heartbeat(self) -> bool:
        msg = SerialMessage(PROTOCOL_VERSION, MsgType.HEARTBEAT, self._seq, 0, {})
        self._seq += 1
        try:
            self.transport.write(msg.encode())
            return True
        except Exception:
            return False

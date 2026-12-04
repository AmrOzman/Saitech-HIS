from __future__ import annotations

import asyncio
import logging
import signal

from sqlalchemy import select

from app.core_infra.config import get_settings
from app.core_infra.database import ensure_schemas_exist, get_engine, get_session_factory
from app.lis_worker.parsers.astm import ACK as ASTM_ACK
from app.lis_worker.parsers.astm import ENQ as ASTM_ENQ
from app.lis_worker.parsers.astm import EOT as ASTM_EOT
from app.lis_worker.parsers.astm import STX as ASTM_STX
from app.lis_worker.parsers.hl7 import MLLP_END, VT
from app.lis_worker.parsers.registry import get_parser
from app.lis_worker.processor import DeviceMessageProcessor
from app.modules.lis.models import Analyzer
from app.shared import model_registry  # noqa: F401

logger = logging.getLogger("saitech.lis_worker")


class LisDeviceWorker:
    """Async TCP/IP (5100+) and optional Serial/COM LIS Device Integration Daemon."""

    def __init__(self) -> None:
        self._servers: list[asyncio.AbstractServer] = []
        self._stop_event = asyncio.Event()

    async def handle_tcp_client(
        self,
        analyzer_id,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        peer = writer.get_extra_info("peername")
        logger.info("Analyzer connection opened from %s (analyzer_id=%s)", peer, analyzer_id)
        session_factory = get_session_factory()
        buffer = bytearray()

        try:
            while not self._stop_event.is_set():
                chunk = await asyncio.wait_for(reader.read(4096), timeout=60.0)
                if not chunk:
                    break

                # ASTM E1381 handshake state support
                if chunk == ASTM_ENQ:
                    buffer.clear()
                    writer.write(ASTM_ACK)
                    await writer.drain()
                    continue

                if ASTM_EOT in chunk:
                    before_eot = chunk.split(ASTM_EOT, 1)[0]
                    if before_eot:
                        buffer.extend(before_eot)
                    if buffer:
                        await self._dispatch_buffer(
                            session_factory, analyzer_id, bytes(buffer), writer
                        )
                        buffer.clear()
                    continue

                buffer.extend(chunk)

                # Respond with ACK per ASTM STX frame while accumulating until EOT
                if ASTM_STX in chunk and b"\n" in chunk and ASTM_EOT not in chunk:
                    writer.write(ASTM_ACK)
                    await writer.drain()
                    continue

                # Complete MLLP frame check
                if VT in buffer and MLLP_END in buffer:
                    await self._dispatch_buffer(
                        session_factory, analyzer_id, bytes(buffer), writer
                    )
                    buffer.clear()
                # Plain newline/ETX frame for legacy TCP devices without MLLP/EOT
                elif VT not in buffer and ASTM_STX not in buffer and (
                    b"\x03" in buffer or b"\n" in buffer or b"\r" in buffer
                ):
                    await self._dispatch_buffer(
                        session_factory, analyzer_id, bytes(buffer), writer
                    )
                    buffer.clear()

        except asyncio.TimeoutError:
            if buffer:
                await self._dispatch_buffer(session_factory, analyzer_id, bytes(buffer), writer)
        except Exception:
            logger.exception("Error in analyzer socket handler (%s)", peer)
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    async def _dispatch_buffer(
        self,
        session_factory,
        analyzer_id,
        raw_bytes: bytes,
        writer: asyncio.StreamWriter,
    ) -> None:
        async with session_factory() as session:
            analyzer = (
                await session.execute(select(Analyzer).where(Analyzer.id == analyzer_id))
            ).scalar_one_or_none()
            if analyzer is None:
                return

            msg, _ = await DeviceMessageProcessor.process_raw_payload(
                session, analyzer=analyzer, raw_payload=raw_bytes
            )
            parser = get_parser(analyzer.protocol)
            parsed = []
            try:
                parsed = parser.parse(raw_bytes)
            except Exception:
                pass
            ack_bytes = parser.build_ack(parsed, accepted=(msg.parse_status != "error"))
            if ack_bytes:
                writer.write(ack_bytes)
                await writer.drain()

    async def start(self) -> None:
        settings = get_settings()
        engine = get_engine()
        await ensure_schemas_exist(engine)

        session_factory = get_session_factory()
        async with session_factory() as session:
            analyzers = list(
                (
                    await session.execute(
                        select(Analyzer).where(
                            Analyzer.is_active.is_(True),
                            Analyzer.deleted_at.is_(None),
                            Analyzer.transport == "tcp_server",
                        )
                    )
                )
                .scalars()
                .all()
            )

        for analyzer in analyzers:
            if analyzer.listen_port:
                aid = analyzer.id
                server = await asyncio.start_server(
                    lambda r, w, _aid=aid: self.handle_tcp_client(_aid, r, w),
                    host=settings.lis_tcp_host,
                    port=analyzer.listen_port,
                )
                self._servers.append(server)
                logger.info(
                    "Listening for %s (%s) on %s:%s",
                    analyzer.code,
                    analyzer.protocol,
                    settings.lis_tcp_host,
                    analyzer.listen_port,
                )

        if settings.lis_serial_enabled:
            await self._start_serial_bridges(analyzers)

        logger.info("LIS Device Listener Worker started (%d TCP server(s))", len(self._servers))

    async def _start_serial_bridges(self, analyzers: list[Analyzer]) -> None:
        try:
            import serial_asyncio  # type: ignore[import-untyped]
        except ImportError:
            logger.warning("pyserial-asyncio not available; serial bridge disabled")
            return

        session_factory = get_session_factory()
        for analyzer in analyzers:
            if analyzer.transport == "serial" and analyzer.serial_port:
                loop = asyncio.get_running_loop()

                class _SerialProto(asyncio.Protocol):
                    def __init__(self, _aid=analyzer.id) -> None:
                        self._aid = _aid
                        self._buf = bytearray()

                    def data_received(self, data: bytes) -> None:
                        self._buf.extend(data)
                        if b"\x04" in data or b"\x03" in data or b"\n" in data:
                            payload = bytes(self._buf)
                            self._buf.clear()
                            asyncio.create_task(self._process(payload))

                    async def _process(self, payload: bytes) -> None:
                        async with session_factory() as session:
                            az = (
                                await session.execute(select(Analyzer).where(Analyzer.id == self._aid))
                            ).scalar_one_or_none()
                            if az:
                                await DeviceMessageProcessor.process_raw_payload(
                                    session, analyzer=az, raw_payload=payload
                                )

                await serial_asyncio.create_serial_connection(
                    loop,
                    _SerialProto,
                    analyzer.serial_port,
                    baudrate=analyzer.baud_rate or 9600,
                )

    async def run_forever(self) -> None:
        await self.start()
        await self._stop_event.wait()
        for srv in self._servers:
            srv.close()
            await srv.wait_closed()

    def stop(self) -> None:
        self._stop_event.set()


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    worker = LisDeviceWorker()
    loop = asyncio.get_running_loop()
    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                loop.add_signal_handler(sig, worker.stop)
            except NotImplementedError:
                pass
    await worker.run_forever()


if __name__ == "__main__":
    asyncio.run(main())

"""Week 12 lab central. Run with the Package A source and echo_host on PYTHONPATH."""
import argparse
import asyncio
import ctypes
import os
from contextlib import ExitStack
from functools import partial
import json
from pathlib import Path
import socket
import struct
import time

from echo_host import ble, i1, reply

SERVICE = '74e40001-0994-465c-bcd4-b94671a54935'
RX = SERVICE.replace('0001-', '0002-')
TX = SERVICE.replace('0001-', '0003-')


def ms():
    return time.monotonic_ns() / 1e6


def emit(file, ev, **fields):
    file.write(json.dumps(dict(ev=ev, **fields)) + '\n')
    file.flush()


class Connection:
    def __init__(self, number, echo_log):
        self.number = number
        self.log = echo_log
        self.fragments = ble.Reassembler()
        self.ids = ble.TransferIds()
        self.first = True

    def feed(self, data):
        result = self.fragments.feed(data, int(ms()))
        if result:
            return (*result, ms())

    async def respond(self, item, mtu, write, receiver, peer):
        stream, packet, received = item
        if stream == ble.STREAM_DIAG_ECHO:
            try:
                rid, mode, answer = reply(packet)
            except i1.Drop:
                return
        else:
            answer, _ = await asyncio.to_thread(receiver.handle, peer, packet, received)
            if answer is None:
                return
        result_ms = ms()
        if self.first:
            emit(self.log, 'first_frame', connection=self.number, t_ms=received)
            self.first = False
        fragments = ble.fragment(answer, stream, self.ids.next(), mtu)
        send_start_ms = ms()
        for fragment in fragments:
            await write(fragment)
        if stream == ble.STREAM_DIAG_ECHO:
            emit(self.log, 'echo', request_id=rid, length=len(packet), mode=mode,
                 t_rx_ms=received, t_result_ms=result_ms, t_tx_start_ms=send_start_ms,
                 t_tx_done_ms=ms(), connection=self.number)


def link_event(packet, file):
    # Linux raw HCI event packet, LE Meta Event. Preserve controller units.
    if len(packet) < 4 or packet[:2] != b'\x04\x3e' or len(packet) != packet[2]+3:
        return
    kind, body = packet[3], packet[4:]
    if kind == 3 and len(body) == 9 and body[0] == 0:
        handle, interval, latency, timeout = struct.unpack_from('<4H', body, 1)
        emit(file, 'conn_update', handle=handle, interval_1250us=interval,
             latency=latency, timeout_10ms=timeout, t_ms=ms())
    elif kind == 12 and len(body) == 5 and body[0] == 0:
        handle, tx, rx = struct.unpack_from('<HBB', body, 1)
        emit(file, 'phy_update', handle=handle, tx_phy=tx, rx_phy=rx, t_ms=ms())
    elif kind == 7 and len(body) == 10:
        handle, tx, _, rx, _ = struct.unpack('<5H', body)
        emit(file, 'data_len', handle=handle, max_tx_octets=tx, max_rx_octets=rx, t_ms=ms())


def open_monitor():
    # The board Python omits Bluetooth sockaddr support. Linux still exposes
    # AF_BLUETOOTH (31), BTPROTO_HCI (1) and the raw HCI channel (0).
    hci = socket.socket(31, socket.SOCK_RAW, 1)
    address = struct.pack('=HHH', 31, 0, 0)
    libc = ctypes.CDLL(None, use_errno=True)
    try:
        if libc.bind(hci.fileno(), address, len(address)) < 0:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
        hci.setsockopt(0, 2, struct.pack('<IIIH2x', 1<<4, 1<<5, 1<<30, 0))
        hci.setblocking(False)
        return hci
    except BaseException:
        hci.close()
        raise


async def live(args, receiver, echo, link, ready=None):
    from bleak import BleakClient, BleakScanner
    from bleak.exc import BleakError
    loop = asyncio.get_running_loop()
    with open_monitor() as hci:
        handles = set()
        reasons = {}
        def hci_event():
            packet = hci.recv(260)
            if len(packet) < 4:
                return
            if packet[:2] == b'\x04\x05' and len(packet) == 7:
                handle = int.from_bytes(packet[4:6], 'little')
                if handle in handles:
                    reasons['peer'] = packet[6]
                    handles.discard(handle)
                return
            if packet[:2] != b'\x04\x3e':
                return
            kind = packet[3]
            if kind in (1, 10) and len(packet) >= (22 if kind == 1 else 34):
                peer = ':'.join('%02X' % n for n in reversed(packet[9:15]))
                if packet[4] == 0 and peer == args.address.upper():
                    handle = int.from_bytes(packet[5:7], 'little')
                    handles.add(handle)
                    reasons.clear()
                    offset = 15 if kind == 1 else 27
                    interval, latency, timeout = struct.unpack_from('<3H',packet,offset)
                    emit(link,'conn_update',handle=handle,interval_1250us=interval,
                         latency=latency,timeout_10ms=timeout,t_ms=ms())
                return
            offset = 4 if kind == 7 else 5
            if int.from_bytes(packet[offset:offset+2],'little') in handles:
                link_event(packet,link)
        loop.add_reader(hci,hci_event)
        try:
            number = 0
            deadline = ms()+getattr(args, "initial_scan_seconds", 30)*1000
            print(f'SCAN_START peer={args.address}', flush=True)
            if ready is not None:
                ready.set()
            attempted = False
            while ms() < deadline:
                device = await BleakScanner.find_device_by_filter(
                    lambda d, _: d.address.upper() == args.address.upper(),
                    timeout=min(3,max(.01,(deadline-ms())/1000)))
                if not device:
                    continue
                attempted = True
                print(f'PEER_SEEN address={device.address}; opening GATT', flush=True)
                lost = asyncio.Event()
                client = BleakClient(device, disconnected_callback=lambda _: lost.set(),
                                     timeout=max(.1,(deadline-ms())/1000))
                conn = None
                try:
                    async with client:
                        if not client.services.get_service(SERVICE):
                            raise ValueError(f'Peer {device.address} lacks ASI GATT service {SERVICE}')
                        number += 1
                        emit(echo,'connected',connection=number,t_ms=ms())
                        conn = Connection(number,echo)
                        queue = asyncio.Queue()
                        def notify(_, data):
                            item = conn.feed(bytes(data))
                            if item:
                                queue.put_nowait(item)
                        await client._backend._acquire_mtu()
                        mtu = client.mtu_size
                        emit(echo,'mtu',connection=number,mtu=mtu,t_ms=ms())
                        await client.start_notify(TX,notify)
                        emit(echo,'ccc_enabled',connection=number,t_ms=ms())
                        if mtu != 247:
                            raise ValueError('Expected MTU 247')
                        while not lost.is_set():
                            try:
                                item = await asyncio.wait_for(queue.get(), .2)
                            except asyncio.TimeoutError:
                                continue
                            await conn.respond(item,mtu,lambda f: client.write_gatt_char(RX,f,response=False),
                                               receiver,device.address)
                except BleakError as error:
                    print(f'GATT_ERROR {error}', flush=True)
                    if not lost.is_set():
                        if not client.is_connected and ms() < deadline:
                            continue
                        raise
                if conn is not None and lost.is_set():
                    conn.fragments.disconnect()
                    emit(echo,'disconnected',connection=number,t_ms=ms(),reason=reasons.get('peer'))
                    print(f'RECONNECT_SCAN peer={args.address}', flush=True)
                    deadline = ms()+30000
                    attempted = False
            state = 'peer seen, GATT session did not open' if attempted else 'no advertisement from target address'
            raise TimeoutError(f'{args.address}: {state}')
        finally:
            loop.remove_reader(hci)


def main():
    from package_a_board import CacheBackend, Receiver, read, verify_models
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('address')
    parser.add_argument('--initial-scan-seconds', type=int, default=30)
    parser.add_argument('--h5-control', action='store_true')
    for name in ('runtime','session','output'):
        parser.add_argument(name,type=Path)
    a = parser.parse_args()
    if a.initial_scan_seconds <= 0:
        parser.error('--initial-scan-seconds must be positive')
    a.output.mkdir()
    deploy = a.runtime/'deploy'
    worker = CacheBackend(a.session/'build/asi-cache-worker', deploy,
                          Path(read(a.session/'d2_environment.json')['cpu_ops']), deploy/'backend.json',
                          a.output/'worker.log', verify_models=partial(verify_models,config=read(deploy/'backend.json')))
    with ExitStack() as stack:
        stack.callback(worker.close)
        receiver = Receiver(worker)
        if a.h5_control:
            from h5_control import serve
            asyncio.run(serve(a.output/'control.sock',partial(live,a,receiver),a.output.parent))
            return
        files = [stack.enter_context((a.output/name).open('x')) for name in
                 ('kv260_echo.jsonl','kv260_link_events.jsonl')]
        asyncio.run(live(a,receiver,*files))


if __name__ == '__main__':
    main()

"""Exercise the live reconnect loop on HOST with two scripted BLE connections."""
import asyncio
import io
import json
import socket
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
from pathlib import Path

import lab_ble as lab


class EndScenario(Exception):
    pass


async def check(vector):
    frame = bytes.fromhex(vector['frame_hex'])
    fragments = lab.ble.fragment(frame, 2, 1, 247)
    assert len(fragments) > 1
    clients = []
    address = '00:00:00:00:00:01'

    class Scanner:
        @staticmethod
        async def find_device_by_filter(predicate, **kwargs):
            if len(clients) == 2:
                raise EndScenario()
            device = SimpleNamespace(address=address)
            assert predicate(device, SimpleNamespace(service_uuids=[]))
            return device

    class Client:
        def __init__(self, device, disconnected_callback, timeout):
            clients.append(self)
            self.close = lambda: disconnected_callback(self)
            self._backend = self
            self.services = SimpleNamespace(get_service=lambda uuid: uuid == lab.SERVICE)
            self.mtu_size = 247
            self.answers = []
            self.is_connected = True

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            self.is_connected = False

        async def _acquire_mtu(self):
            pass

        async def start_notify(self, char, callback):
            assert char == lab.TX
            if len(clients) == 1:
                callback(char, fragments[0])
                self.close()
            else:
                for part in fragments[1:] + fragments:
                    callback(char, part)

        async def write_gatt_char(self, char, data, response):
            assert char == lab.RX
            self.answers.append(data)
            self.close()

    bleak = ModuleType('bleak')
    bleak.BleakScanner, bleak.BleakClient = Scanner, Client
    exc = ModuleType('bleak.exc')
    exc.BleakError = OSError
    reader, writer = socket.socketpair()
    class Monitor:
        def __enter__(self): return reader
        def __exit__(self,*args): reader.close()

    echo, link = io.StringIO(), io.StringIO()
    try:
        with patch.dict(sys.modules,{'bleak':bleak,'bleak.exc':exc}), patch.object(lab,'open_monitor',return_value=Monitor()):
            try:
                await lab.live(SimpleNamespace(address=address),None,echo,link)
            except EndScenario:
                pass
    finally:
        writer.close()
    events = [json.loads(line) for line in echo.getvalue().splitlines()]
    for ev in ('connected','ccc_enabled','mtu','disconnected'):
        assert [r['connection'] for r in events if r['ev']==ev] == [1,2]
    assert [r['connection'] for r in events if r['ev']=='echo'] == [2]
    assembler = lab.ble.Reassembler()
    for part in clients[1].answers:
        result = assembler.feed(part,0)
    assert result == (2, bytes.fromhex(vector['answer_hex']))
    print('PASS reconnect, CCC twice, stale fragments dropped, new full response verified')


if __name__ == '__main__':
    cases = json.loads(Path(sys.argv[1]).read_bytes())['vectors']
    asyncio.run(asyncio.wait_for(check(next(c for c in cases if c['length']==512 and c['mode']=='full')),4))

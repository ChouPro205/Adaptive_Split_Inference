"""Replay supplied diagnostic frames and HCI fixtures. No BLE peer required."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from lab_ble import Connection, ble, emit, link_event, ms
from echo_host import VECTORS_SHA


async def check(vectors,supplement,output):
    assert hashlib.sha256(vectors.read_bytes()).hexdigest() == VECTORS_SHA
    cases = json.loads(vectors.read_bytes())['vectors'] + json.loads(supplement.read_bytes())
    output.mkdir()
    with (output/'kv260_echo.jsonl').open('x') as echo, (output/'kv260_link_events.jsonl').open('x') as link:
        for number, mtu in enumerate((23,247),1):
            conn = Connection(number, echo)
            emit(echo,'connected',connection=number,t_ms=ms())
            emit(echo,'mtu',connection=number,mtu=mtu,t_ms=ms())
            emit(echo,'ccc_enabled',connection=number,t_ms=ms())
            # Test input only. HCI fields pass through the live parser.
            for packet in ('043e0a030001000c0000009001','043e060c0001000202','043e0b070100fb004808fb004808'):
                link_event(bytes.fromhex(packet),link)
            for tid,case in enumerate(cases,1):
                frame = bytes.fromhex(case['frame_hex'])
                fragments = ble.fragment(frame,2,tid,mtu)
                if tid == 1 and mtu == 23:
                    assert conn.feed(fragments[0]) is None
                    conn.fragments.disconnect()
                    assert all(conn.feed(f) is None for f in fragments[1:])
                for f in fragments:
                    item = conn.feed(f)
                responses = []
                async def write(f):
                    responses.append(f)
                await conn.respond(item,mtu,write,None,'replay')
                remote = ble.Reassembler()
                for f in responses:
                    answer = remote.feed(f,0)
                assert answer == (2,bytes.fromhex(case['answer_hex']))
            damaged = bytearray(frame)
            damaged[-1] ^= 1
            for f in ble.fragment(damaged,2,tid+1,mtu):
                item = conn.feed(f)
            responses.clear()
            await conn.respond(item,mtu,write,None,'replay')
            assert not responses
            emit(echo,'disconnected',connection=number,t_ms=ms(),reason=19)
    (output/'scope.json').write_text(json.dumps(dict(scope='SIMULATED_PEER_AND_HCI',checks=2*len(cases)))+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('vectors','supplement','output'):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    asyncio.run(check(args.vectors,args.supplement,args.output))

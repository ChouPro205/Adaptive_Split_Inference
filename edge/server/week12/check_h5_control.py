"""Verify two independently closed H5 logs over the actual Unix control socket."""
import asyncio
import json
from pathlib import Path
import tempfile

from h5_control import serve


async def check(root):
    socket = root/'control.sock'
    connections = 0

    async def lab(echo, link, ready):
        nonlocal connections
        connections += 1
        for index in (1,2):
            echo.write(json.dumps(dict(ev='connected',connection=index,fixture=connections))+'\n')
        link.write(json.dumps(dict(ev='phy_update',tx_phy=3,rx_phy=3,fixture=connections))+'\n')
        ready.set()
        await asyncio.Event().wait()

    task = asyncio.create_task(serve(socket,lab,root))
    while not socket.exists():
        if task.done():
            await task
        await asyncio.sleep(.01)

    async def send(action, output=None):
        reader, writer = await asyncio.open_unix_connection(str(socket))
        try:
            writer.write((json.dumps(dict(action=action,output=output))+'\n').encode())
            await writer.drain()
            return json.loads(await reader.readline())
        finally:
            writer.close()
            await writer.wait_closed()

    snapshots = {}
    for phase in (1,2):
        out = root/f'phase_{phase}'/'service'
        out.parent.mkdir()
        assert (await send('open',str(out)))['state']=='scanning_or_connected'
        assert not (await send('open',str(out)))['ok']
        assert not (await send('quit'))['ok']
        assert (await send('close'))['state']=='closed'
        assert not task.done()
        for name in ('kv260_echo.jsonl','kv260_link_events.jsonl'):
            path = out/name
            snapshots[path] = path.read_bytes()
            events = [json.loads(line) for line in snapshots[path].splitlines()]
            assert {e['fixture'] for e in events} == {phase}
            if name == 'kv260_echo.jsonl':
                assert [e['connection'] for e in events] == [1,2]
    assert all(path.read_bytes()==contents for path,contents in snapshots.items())
    assert (await send('quit'))['state']=='stopped'
    await task
    print('PASS same central task, two separately closed pairs, no connection-row mixing')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='h5-control-') as folder:
        asyncio.run(asyncio.wait_for(check(Path(folder)),10))

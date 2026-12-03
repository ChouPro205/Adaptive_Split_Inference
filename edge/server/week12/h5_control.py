"""Start and seal independent H5 JSONL pairs in one central process."""
import argparse
import asyncio
from contextlib import ExitStack, suppress
import json
from pathlib import Path
import socket


class Sessions:
    def __init__(self, run, directory):
        self.run = run
        self.directory = directory.resolve()
        self.task = None
        self.output = None
        self.ready = None
        self.lock = asyncio.Lock()
        self.shutdown = asyncio.Event()

    async def record(self, output):
        with ExitStack() as stack:
            echo, link = [stack.enter_context((output / name).open('x')) for name in
                          ('kv260_echo.jsonl', 'kv260_link_events.jsonl')]
            await self.run(echo, link, self.ready)

    async def finish(self):
        if self.task is None:
            return
        task, self.task = self.task, None
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    async def command(self, request):
        async with self.lock:
            action = request['action']
            if action == 'status':
                if self.task and self.task.done():
                    await self.task
                return dict(state='scanning_or_connected' if self.task else 'idle',
                            output=str(self.output) if self.output else None)
            if action == 'quit':
                if self.task is not None:
                    raise ValueError('Close the current phase before stopping the central')
                return dict(state='stopped')
            if action == 'close':
                await self.finish()
                return dict(state='closed', output=str(self.output))
            if action != 'open' or self.task is not None:
                raise ValueError('Close the current phase before opening a new one')
            output = Path(request['output']).resolve()
            if output.name != 'service' or output.parent.parent != self.directory:
                raise ValueError('Expected an existing phase directory under the approved lab root')
            output.mkdir()
            self.output, self.ready = output, asyncio.Event()
            self.task = asyncio.create_task(self.record(output))
            ready = asyncio.create_task(self.ready.wait())
            try:
                await asyncio.wait((ready,self.task),return_when=asyncio.FIRST_COMPLETED,timeout=5)
                if self.task.done():
                    await self.task
                if not self.ready.is_set():
                    raise TimeoutError('Central did not enter scan')
            except BaseException:
                await self.finish()
                raise
            finally:
                ready.cancel()
            return dict(state='scanning_or_connected',output=str(output))

    async def handle(self, reader, writer):
        try:
            request = json.loads(await asyncio.wait_for(reader.readline(),5))
            result = await self.command(request)
            response = dict(ok=True,**result)
        except Exception as error:
            response = dict(ok=False,error=str(error))
        try:
            writer.write((json.dumps(response)+'\n').encode())
            await writer.drain()
            if response.get('state') == 'stopped':
                self.shutdown.set()
        finally:
            writer.close()
            await writer.wait_closed()


async def serve(path, run, directory):
    controller = Sessions(run,directory)
    server = await asyncio.start_unix_server(controller.handle,path=path)
    path.chmod(0o600)
    try:
        async with server:
            print(f'H5_CONTROL_READY {path}',flush=True)
            await controller.shutdown.wait()
    finally:
        await controller.finish()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('socket',type=Path)
    parser.add_argument('action',choices=('open','close','status','quit'))
    parser.add_argument('output',nargs='?')
    a = parser.parse_args()
    if (a.action == 'open') != bool(a.output):
        parser.error('Only open requires the phase output directory')
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(20)
        client.connect(str(a.socket))
        client.sendall((json.dumps(dict(action=a.action,output=a.output))+'\n').encode())
        with client.makefile('r') as stream:
            reply = json.loads(stream.readline())
    print(json.dumps(reply))
    if not reply['ok']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()

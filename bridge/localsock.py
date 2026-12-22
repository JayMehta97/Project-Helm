"""Local Unix socket (~/.helm/bridge.sock, mode 600, token-protected).

Two kinds of clients:
  * hook script: one line  {"t":"hook","token":..,"iterm":..,"payload":{..}}  then closes.
  * iTerm2 helper: persistent; first line {"t":"hello","role":"iterm","token":..}; then JSON lines both ways:
      bridge -> helper  {"id":N,"op":"list"|"screen"|"send"|"keys"|"create_tab"|"close"|"watch"|"unwatch",..}
      helper -> bridge  {"id":N,"ok":true,"result":..} | {"id":N,"ok":false,"error":..}
                        {"ev":"sessions_changed"} | {"ev":"screen","sid":..,"lines":[..]} | {"ev":"typing","sid":..}
"""
import asyncio, hmac, json, logging, os

from bridge import config

log = logging.getLogger("helm.localsock")


class ITermLink:
    """RPC to the iTerm2 helper. Requests fail fast with ITermUnavailable when it isn't connected."""

    def __init__(self):
        self.writer = None
        self.pending = {}
        self.next_id = 1
        self.on_event = None  # async callback(dict)

    @property
    def connected(self):
        return self.writer is not None

    async def call(self, op, timeout=8.0, **kw):
        if not self.writer:
            raise ITermUnavailable("iTerm2 helper not connected (is iTerm2 running?)")
        rid = self.next_id
        self.next_id += 1
        fut = asyncio.get_running_loop().create_future()
        self.pending[rid] = fut
        self.writer.write((json.dumps({"id": rid, "op": op, **kw}) + "\n").encode())
        await self.writer.drain()
        try:
            msg = await asyncio.wait_for(fut, timeout)
        finally:
            self.pending.pop(rid, None)
        if not msg.get("ok"):
            raise ITermError(msg.get("error", "unknown error"))
        return msg.get("result")

    async def serve(self, reader, writer):
        if self.writer:  # replace a stale helper connection
            try:
                self.writer.close()
            except Exception:
                pass
        self.writer = writer
        log.info("iTerm2 helper connected")
        if self.on_event:
            await self.on_event({"ev": "helper_connected"})
        try:
            while line := await reader.readline():
                msg = json.loads(line)
                if "id" in msg and msg["id"] in self.pending:
                    self.pending[msg["id"]].set_result(msg)
                elif "ev" in msg and self.on_event:
                    await self.on_event(msg)
        finally:
            if self.writer is writer:
                self.writer = None
                for f in self.pending.values():
                    if not f.done():
                        f.set_exception(ITermUnavailable("iTerm2 helper disconnected"))
                log.info("iTerm2 helper disconnected")
                if self.on_event:
                    await self.on_event({"ev": "helper_disconnected"})


class ITermUnavailable(Exception):
    pass


class ITermError(Exception):
    pass


async def start(iterm: ITermLink, on_hook):
    token = config.local_token()

    async def handle(reader, writer):
        try:
            first = await asyncio.wait_for(reader.readline(), 5)
            msg = json.loads(first)
            if not hmac.compare_digest(str(msg.get("token", "")), token):
                writer.close()
                return
            if msg.get("t") == "hook":
                await on_hook(msg.get("iterm"), msg.get("payload") or {})
                writer.close()
            elif msg.get("t") == "hello" and msg.get("role") == "iterm":
                await iterm.serve(reader, writer)
            else:
                writer.close()
        except Exception as e:  # never let a bad client crash the bridge
            log.warning("local client error: %s", e)
            try:
                writer.close()
            except Exception:
                pass

    config.ensure_dirs()
    if os.path.exists(config.BRIDGE_SOCK):
        os.unlink(config.BRIDGE_SOCK)
    server = await asyncio.start_unix_server(handle, path=config.BRIDGE_SOCK, limit=8 * 1024 * 1024)
    os.chmod(config.BRIDGE_SOCK, 0o600)
    return server

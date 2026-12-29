"""Lists an extension lets the owner add to, edit and remove from its settings (kind="manager"), one guided step at a time."""
import asyncio

from aiohttp import web

from ..core import i18n

STEP_WAIT = 6
FLOW_LIFE = 600
MAX_BODY = 200_000


class Flow:
    """One conversation with the owner: `ask` shows fields and waits for the answer, `tell` shows a text while the extension works."""

    def __init__(self):
        self.step = {"busy": True}
        self.moved = asyncio.Event()
        self.answer = None
        self.task = None

    def show(self, **step):
        self.step = step
        self.moved.set()

    def tell(self, title, text=""):
        self.show(busy=True, title=title, text=text)

    async def ask(self, title, fields=(), text="", submit=None, values=None, error=None):
        self.answer = asyncio.get_running_loop().create_future()
        self.show(title=title, text=text, fields=list(fields), submit=submit, values=values or {}, error=error)
        answer = await self.answer
        self.show(busy=True, title=title)
        return answer


class Manager:
    """`listing()` gives {"items": [...], "found": [...], "add": label or None, ...}. `flows` maps what a button asks for to a coroutine
    function called with the flow, the id of the row and the kind it was started with."""

    def __init__(self, plugin, listing, flows):
        self.plugin, self.listing, self.flows = plugin, listing, flows
        self.flow = None

    def close(self):
        if self.flow and self.flow.task:
            self.flow.task.cancel()
        self.flow = None

    def _step(self):
        if not self.flow:
            return None
        folder = self.plugin.folder / "locales" if self.plugin.folder else None
        step = dict(self.flow.step)
        step["fields"] = [i18n.translate_field(f, folder) for f in step.get("fields") or ()]
        return step

    async def _run(self, flow, fn, row, kind):
        try:
            async with asyncio.timeout(FLOW_LIFE):
                said = await fn(flow, row, kind)
            flow.show(done=True, text=said if isinstance(said, str) else "")
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            flow.show(done=True, error=self.plugin.t("core.took_too_long"))
        except (OSError, RuntimeError, ValueError, LookupError) as e:
            flow.show(done=True, error=str(e) or type(e).__name__)
        except Exception as e:
            print(f"{self.plugin.id}: setup step failed: {e!r}", flush=True)
            flow.show(done=True, error=str(e) or type(e).__name__)

    async def _moved(self, flow):
        # The next step usually comes at once: waiting for it here saves the editor a flash of its spinner.
        try:
            async with asyncio.timeout(STEP_WAIT):
                while True:
                    flow.moved.clear()
                    if not flow.step.get("busy") or flow.step.get("text"):
                        return
                    await flow.moved.wait()
        except TimeoutError:
            pass

    async def _body(self):
        found = self.listing()
        if asyncio.iscoroutine(found):
            found = await found
        step = self._step()
        if step and step.get("done"):
            self.flow = None
        return web.json_response({**found, "step": step})

    async def get(self, req):
        if req.get("role") != "admin":
            raise web.HTTPForbidden()
        if self.flow and req.query.get("step"):
            step = self._step()
            if not step.get("done"):
                return web.json_response({"step": step})
        return await self._body()

    async def post(self, req):
        if req.get("role") != "admin":
            raise web.HTTPForbidden()
        if (req.content_length or 0) > MAX_BODY:
            raise web.HTTPRequestEntityTooLarge(max_size=MAX_BODY, actual_size=req.content_length)
        try:
            body = await req.json()
        except ValueError:
            raise web.HTTPBadRequest() from None
        if not isinstance(body, dict):
            raise web.HTTPBadRequest()
        what = body.get("do")
        if what == "cancel":
            self.close()
        elif what == "answer":
            flow = self.flow
            if not flow or not flow.answer or flow.answer.done():
                raise web.HTTPConflict(text=self.plugin.t("core.setup_step_over"))
            flow.show(busy=True, title=flow.step.get("title"))
            flow.answer.set_result(body["values"] if isinstance(body.get("values"), dict) else {})
            await self._moved(flow)
        elif fn := self.flows.get(what):
            self.close()
            flow = self.flow = Flow()
            flow.task = asyncio.create_task(self._run(flow, fn, str(body.get("id") or ""), str(body.get("kind") or "")))
            await self._moved(flow)
        else:
            raise web.HTTPBadRequest()
        return await self._body()

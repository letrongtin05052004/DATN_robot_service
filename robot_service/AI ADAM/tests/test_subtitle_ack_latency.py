import asyncio
import json

from src.ws_server import RobotWebSocketServer


class FakeWS:
    def __init__(self, addr="fake"):
        self.remote_address = addr
        self.received = []
        self.sent_event = asyncio.Event()
        self.closed = False
        self.send_lock = asyncio.Lock()

    async def send(self, message):
        payload = json.loads(message)
        self.received.append(payload)
        self.sent_event.set()

    async def close(self):
        self.closed = True


class SlowFakeWS(FakeWS):
    def __init__(self, addr="slow"):
        super().__init__(addr)
        self.first_send_started = asyncio.Event()
        self.gate = asyncio.Event()
        self.send_calls = 0

    async def send(self, message):
        self.send_calls += 1
        if self.send_calls == 1:
            self.first_send_started.set()
            await self.gate.wait()
        await super().send(message)


class FailingFakeWS(FakeWS):
    def __init__(self, addr="failing"):
        super().__init__(addr)
        self._send_count = 0

    async def send(self, message):
        raise ConnectionError("send failed")


class OrderedSlowSet(set):
    def __init__(self):
        super().__init__()
        self._order = []

    def add(self, item):
        if item not in self:
            self._order.append(item)
        super().add(item)

    def discard(self, item):
        super().discard(item)
        if item in self._order:
            self._order.remove(item)

    def __iter__(self):
        return iter(list(self._order))


def test_healthy_isolation_and_fifo_when_slow_blocked():
    async def run():
        server = RobotWebSocketServer()
        slow = SlowFakeWS("slow")
        healthy = FakeWS("healthy")
        server._clients = OrderedSlowSet()
        server._clients.add(slow)
        server._clients.add(healthy)
        server._loop = asyncio.get_running_loop()

        active_payload = {"type": "mouth", "active": True, "message_id": "m1"}
        terminal_payload = {"type": "mouth", "active": False, "message_id": "m1"}
        active_msg = json.dumps(active_payload, ensure_ascii=False)
        terminal_msg = json.dumps(terminal_payload, ensure_ascii=False)

        active_task = asyncio.create_task(server._broadcast_async(active_msg))
        await slow.first_send_started.wait()
        assert slow.send_calls == 1
        assert slow.received == []

        terminal_task = asyncio.create_task(server._broadcast_async(terminal_msg))
        await asyncio.sleep(0)

        got_both = asyncio.Event()
        async def wait_healthy():
            while len(healthy.received) < 2:
                await asyncio.sleep(0)
            got_both.set()

        waiter = asyncio.create_task(wait_healthy())
        await asyncio.wait_for(got_both.wait(), timeout=0.5)
        assert healthy.received == [active_payload, terminal_payload]
        assert slow.received == []

        slow.gate.set()
        await asyncio.wait_for(asyncio.gather(active_task, terminal_task), timeout=0.5)
        assert slow.received == [active_payload, terminal_payload]
        assert server._clients == {slow, healthy}
        assert not slow.closed
        assert not healthy.closed
        waiter.cancel()

    asyncio.run(run())


def test_slow_send_timeout_removes_client_and_next_reaches_healthy():
    original_wait_for = asyncio.wait_for

    async def fast_wait_for(awaitable, timeout):
        if timeout == 1.0:
            timeout = 0.02
        return await original_wait_for(awaitable, timeout)

    asyncio.wait_for = fast_wait_for
    try:
        async def run():
            server = RobotWebSocketServer()
            slow = SlowFakeWS("slow")
            healthy = FakeWS("healthy")
            server._clients = OrderedSlowSet()
            server._clients.add(slow)
            server._clients.add(healthy)
            server._loop = asyncio.get_running_loop()

            msg1 = json.dumps({"type": "mouth", "active": True, "message_id": "m1"}, ensure_ascii=False)
            msg2 = json.dumps({"type": "mouth", "active": False, "message_id": "m1"}, ensure_ascii=False)

            await server._broadcast_async(msg1)
            assert slow not in server._clients
            assert healthy in server._clients
            assert not server._send_locks.get(slow)
            assert slow.closed
            healthy.received.clear()
            healthy.sent_event.clear()

            await server._broadcast_async(msg2)
            payload2 = json.loads(msg2)
            assert healthy.received == [payload2]

        asyncio.run(run())
    finally:
        asyncio.wait_for = original_wait_for


def test_failing_send_removes_bad_client_healthy_receives():
    async def run():
        server = RobotWebSocketServer()
        bad = FailingFakeWS("bad")
        healthy = FakeWS("healthy")
        server._clients = OrderedSlowSet()
        server._clients.add(bad)
        server._clients.add(healthy)
        server._loop = asyncio.get_running_loop()

        payload = {"type": "mouth", "active": True, "message_id": "m1"}
        msg = json.dumps(payload, ensure_ascii=False)
        await server._broadcast_async(msg)

        assert bad not in server._clients
        assert healthy in server._clients
        assert bad.closed
        assert server._send_locks.get(bad) is None
        assert healthy.received == [payload]

    asyncio.run(run())


def test_handle_client_disconnect_cleanup():
    async def run():
        server = RobotWebSocketServer()
        server._loop = asyncio.get_running_loop()

        class AsyncIterWS(FakeWS):
            def __init__(self):
                super().__init__("real_disconnect")
                self.send_lock = None

            def __aiter__(self):
                return self

            async def __anext__(self):
                await asyncio.sleep(0)
                raise ConnectionError("client disconnected")

        ws = AsyncIterWS()
        server._clients.add(ws)
        server._send_locks[ws] = asyncio.Lock()
        await server._handle_client(ws)
        assert ws not in server._clients
        assert server._send_locks.get(ws) is None

    asyncio.run(run())

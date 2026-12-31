"""Tests custom_components/sharp_tv/tv.py against a pretend TV on this machine (127.0.0.2). Never touches the real TV.
  python3 tests/test_tv.py"""
import asyncio, importlib.util, os, re, sys, types

# No aiohttp needed: the DLNA half talks to a stand-in in memory. The button half uses real UDP.
sys.modules["aiohttp"] = types.SimpleNamespace(ClientError=type("ClientError", (Exception,), {}), ClientTimeout=lambda **k: k)

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("tv", os.path.join(here, "../custom_components/sharp_tv/tv.py"))
tv = importlib.util.module_from_spec(spec); spec.loader.exec_module(tv)
HOST = "127.0.0.2"
pressed, dlna, drop, noack = [], {"Volume": 6, "Mute": 0}, [0], [False]


class Cc(asyncio.DatagramProtocol):
    def connection_made(self, t): self.t = t; self.sus = False
    def datagram_received(self, d, a):
        if d == b"SUS\0": self.sus = True; return
        m = re.fullmatch(rb"CMD (\d{6})\r\n1\r\n1HISENSE_DELIMITER2HISENSE_DELIMITER2HISENSE_DELIMITER(KEY_\w+?)HISENSE_DELIMITER10HISENSE_DELIMITER0HISENSE_DELIMITER0\r\n\r\n\0", d)
        assert m and self.sus and int(m[1]) == len(m[2]) + 129, d
        pressed.append(m[2].decode())
        if not noack[0]: self.t.sendto(b"HEA 0000\r\n", a)


class Ct(asyncio.DatagramProtocol):
    def connection_made(self, t): self.t = t; self.step = 0
    def datagram_received(self, d, a): asyncio.ensure_future(self.go(d, a))
    async def go(self, d, a):
        if self.step == 0: assert d == b"SUS\0"; self.step = 1
        elif self.step == 1: assert d.startswith(b"CTCREATE\r\nMAC: "); self.step = 2; self.t.sendto(b"STATUS 500\r\nVERSION: 0001\r\n\r\n", a)
        elif self.step == 2: assert d.startswith(b"CCCREATE\r\nID: "); self.t.sendto(await port(Cc), a)


class Cm(asyncio.DatagramProtocol):
    def connection_made(self, t): self.t = t
    def datagram_received(self, d, a): asyncio.ensure_future(self.go(d, a))
    async def go(self, d, a):
        assert d == b"CTCREATE\r\nID: 93901743\r\n\r\n\0"
        if drop[0]: drop[0] -= 1; return
        self.t.sendto(await port(Ct), a)


async def port(kind):
    t, _ = await asyncio.get_running_loop().create_datagram_endpoint(kind, local_addr=(HOST, 0))
    return b"STATUS 500\r\nPORT: %d   \r\nID: 93901743\r\n\r\n\0" % t.get_extra_info("sockname")[1]


class Session:
    status, off = 200, False
    def post(self, url, data, headers, timeout):
        assert url == f"http://{HOST}:38400/upnp/control/mingusrcr"
        self.action = headers["SOAPACTION"].strip('"').split("#")[1]; self.body = data.decode(); return self
    async def __aenter__(self):
        if self.off: raise sys.modules["aiohttp"].ClientError()
        self.what = self.action[3:]
        if self.action.startswith("Set"): dlna[self.what] = int(re.search(rf"<Desired{self.what}>(\d+)<", self.body)[1])
        return self
    async def __aexit__(self, *a): pass
    async def text(self): return f"<x><Current{self.what}>{dlna[self.what]}</Current{self.what}></x>"


async def main():
    ok = lambda name, good: (print("ok  " if good else "FAIL", name), good)[1]
    res = []
    await asyncio.get_running_loop().create_datagram_endpoint(Cm, local_addr=(HOST, tv.REMOTE_PORT))
    s = Session()
    if True:
        t = tv.SharpTv(s, HOST, "02:00:00:00:00:01")
        res.append(ok("message is the one that worked on the real TV", tv.key_message("KEY_MUTE").startswith(b"CMD 000137\r\n1\r\n1HISENSE")))
        res.append(ok("status", await t.status() == (6, False)))
        await t.set_volume(30); await t.set_mute(True)
        res.append(ok("volume and mute", await t.status() == (30, True)))
        await t.set_volume(500); res.append(ok("volume stays within 0-100", dlna["Volume"] == 100))
        await t.press("KEY_UP"); res.append(ok("press", pressed == ["KEY_UP"]))
        pressed.clear(); await asyncio.gather(*(t.press(k) for k in ("KEY_1", "KEY_2", "KEY_3")))
        res.append(ok("three at once arrive once each, in order", pressed == ["KEY_1", "KEY_2", "KEY_3"]))
        pressed.clear(); drop[0] = 2; await t.press("KEY_OK"); res.append(ok("lost hello is repeated, press sent once", pressed == ["KEY_OK"]))
        pressed.clear(); noack[0] = True; await t.press("KEY_OK"); res.append(ok("no confirmation: not pressed again", pressed == ["KEY_OK"])); noack[0] = False
        for bad in ("KEY_UP\r\nX", "rm -rf", "key_up"):
            try: await t.press(bad); res.append(ok(f"refuses {bad!r}", False))
            except ValueError: res.append(ok(f"refuses {bad!r}", True))
        drop[0] = 99
        try: await t.press("KEY_OK"); res.append(ok("TV off: error", False))
        except tv.NO_ANSWER: res.append(ok("TV off: error", True))
        s.off = True
        try: await t.status(); res.append(ok("TV off: status error", False))
        except tv.NO_ANSWER: res.append(ok("TV off: status error", True))
    sys.exit(0 if all(res) else 1)

asyncio.run(main())

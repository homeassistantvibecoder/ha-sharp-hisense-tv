"""Tests custom_components/sharp_tv/power.py with a pretend TV that is slow like the real one (1 s here = 0.02 s).
  python3 tests/test_power.py"""
import asyncio, importlib.util, os, sys, time
spec = importlib.util.spec_from_file_location("power", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../custom_components/sharp_tv/power.py"))
power = importlib.util.module_from_spec(spec); spec.loader.exec_module(power)
S = .02
res = []
def ok(name, good): print("ok  " if good else "FAIL", name); res.append(good)


class Tv:
    """Goes off 5 s after the power button, on 4 s after a wake-up; ignores wake-ups while on or for 6 s after going off."""
    def __init__(self, on, lose_off=0): self.on, self.deaf, self.lose, self.offs, self.wakes, self.log = on, 0, lose_off, 0, 0, []
    async def is_up(self): return self.on
    async def off(self):
        self.offs += 1
        if self.lose: self.lose -= 1; return
        asyncio.get_running_loop().call_later(5 * S, self._toggle)
    def _toggle(self): self.on = not self.on; self.deaf = time.monotonic() + 6 * S; self.log.append(self.on)
    async def wake(self):
        self.wakes += 1
        if not self.on and time.monotonic() > self.deaf and not getattr(self, "coming", 0):
            self.coming = 1; asyncio.get_running_loop().call_later(4 * S, self._up)
    def _up(self): self.on, self.coming = True, 0; self.log.append(True)


def make(tv):
    seen = []
    p = power.Power(tv.is_up, tv.wake, tv.off, lambda: seen.append(p.wanted), asyncio.ensure_future, settle=15 * S, on_for=45 * S, tick=S)
    return p, seen

async def done(p):
    for _ in range(4000):
        if p.wanted is None: return
        await asyncio.sleep(S / 4)

async def main():
    tv = Tv(True); p, seen = make(tv); p.ask(False)
    ok("off shows at once", p.wanted is False and seen == [False]); await done(p); ok("off: pressed once, TV off", not tv.on and tv.offs == 1 and seen == [False, None])
    p.ask(True); ok("on shows at once", p.wanted is True); await done(p); ok("on right after off, while the TV still ignores wake-ups", tv.on)
    tv = Tv(True); p, seen = make(tv); p.ask(False); await asyncio.sleep(1 * S); p.ask(True)
    ok("off then on within a second shows on", p.wanted is True); await done(p); await asyncio.sleep(15 * S); ok("...and the TV ends up on", tv.on and tv.offs == 1)
    ok("...without a flicker back to the old state", seen == [False, True, None])
    tv = Tv(True, lose_off=1); p, _ = make(tv); p.ask(False); await done(p); ok("Alexa missed the first off: tried again", not tv.on and tv.offs == 2)
    tv = Tv(True, lose_off=9); p, _ = make(tv); p.ask(False); await done(p); ok("off never works: gives up after 2, shows the truth (on)", tv.on and tv.offs == 2 and p.wanted is None)
    tv = Tv(True); p, _ = make(tv); [p.ask(False) for _ in range(5)]; await done(p); await asyncio.sleep(8 * S); ok("off tapped 5 times = one press", not tv.on and tv.offs == 1)
    tv = Tv(False); p, _ = make(tv); p.ask(True); await asyncio.sleep(2 * S); p.ask(False); await done(p); await asyncio.sleep(12 * S); ok("off while it's waking up: ends off, power pressed once it's on", not tv.on and tv.offs == 1); ok("no task left", p._task is None and p.wanted is None)
    tv = Tv(False); p, _ = make(tv); p.ask(False); await done(p); ok("off while already off: power button not touched", tv.offs == 0 and not tv.on)
    tv = Tv(True); slow = tv.is_up
    async def is_up():
        if not tv.on: await asyncio.sleep(1.5 * S)   # no answer takes a while
        return await slow()
    tv.is_up = is_up; asyncio.get_running_loop(); p, _ = make(tv)
    async def off(): tv.offs += 1; asyncio.get_running_loop().call_later(13.5 * S, tv._toggle)
    p._off = off; p.ask(False); await done(p); ok("very slow to go off: not pressed again just as it does", not tv.on and tv.offs == 1)
    sys.exit(0 if all(res) else 1)
asyncio.run(main())

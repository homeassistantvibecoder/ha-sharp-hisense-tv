"""Turning the TV on and off, which takes it 5-20 seconds. No Home Assistant in here.

`wanted` is what was asked for last (True/False) until the TV gets there or time is up, then None.
A newer press always replaces the one before it, so Off and then On quickly really ends with the TV on."""
import asyncio
import time

SETTLE = 15        # after Off: how long the TV may take to go down before trying again
ON_FOR = 45        # how long to keep waking it
STAYS_UP = 3       # answers this many checks in a row = really on


class Power:
    def __init__(self, is_up, wake, off, changed, start, settle=SETTLE, on_for=ON_FOR, tick=1.0):
        self._is_up, self._wake, self._off = is_up, wake, off          # async functions
        self._changed, self._start = changed, start                    # tell everyone; start a task in the background
        self._settle, self._on_for, self._tick = settle, on_for, tick
        self.wanted = None
        self._task = None
        self._going_down = 0   # the TV may still answer until then, although Off was pressed

    def ask(self, on):
        """Returns at once; the work goes on in the background."""
        if self.wanted is on:
            return   # already busy with exactly that
        self.stop()
        self.wanted = on
        self._changed()
        self._task = self._start(self._run(on))

    def stop(self):
        if self._task:
            self._task.cancel()
        self._task = None
        self.wanted = None

    async def _run(self, on):
        try:
            await (self._turn_on() if on else self._turn_off())
        finally:
            if self._task is asyncio.current_task():   # not replaced by a newer press
                self._task = None
                self.wanted = None
                self._changed()

    async def _wait_down(self, seconds):
        """True once the TV has missed two checks in a row."""
        end, misses = time.monotonic() + seconds, 0
        while time.monotonic() < end or misses:   # never stop on a single miss: it may just have gone off
            misses = 0 if await self._is_up() else misses + 1
            if misses >= 2:
                return True
            await asyncio.sleep(self._tick)
        return False

    async def _wait_up(self, seconds):
        end = time.monotonic() + seconds
        while not (up := await self._is_up()) and time.monotonic() < end:
            await asyncio.sleep(self._tick)
        return up

    async def _turn_off(self):
        if not await self._wait_up(self._settle):   # pressed while it was waking up: only press power once it's on
            return
        for _ in range(2):   # a second try only while the TV is still on: its power button is a toggle
            self._going_down = time.monotonic() + self._settle
            await self._off()
            if await self._wait_down(self._settle):
                self._going_down = 0
                return

    async def _turn_on(self):
        left = self._going_down - time.monotonic()
        if left > 0:   # Off was pressed just before: let that finish, or the TV would go off after all
            await self._wait_down(left)
        self._going_down = 0
        end, ups = time.monotonic() + self._on_for, 0
        while time.monotonic() < end:
            ups = ups + 1 if await self._is_up() else 0
            if ups >= STAYS_UP:
                return
            if not ups:
                await self._wake()
            await asyncio.sleep(self._tick)

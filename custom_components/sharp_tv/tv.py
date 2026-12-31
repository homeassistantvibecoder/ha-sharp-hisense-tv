"""Talks to a Sharp TV made by Hisense (about 2017), all on the home network. No Home Assistant in here.

Buttons: the TV's old phone-remote protocol over UDP, worked out by github.com/BVMiko/hisense-udp (MIT).
  port 60030 "CTCREATE" -> a port for CT; there "SUS" + "CTCREATE" + "CCCREATE" -> a port for CC; there "SUS" + "CMD ... KEY_X".
  Keep the messages exactly like this: badly formed ones are said to hang the TV's remote service until it's unplugged.
Volume, mute and on/off: DLNA on port 38400 (it doesn't answer while the TV is off).
Turning on: Wake-on-LAN (on the TV: Settings > Network > Wake on Wireless Network).
"""
import asyncio
import logging
import re
import socket

import aiohttp

_LOGGER = logging.getLogger(__name__)
REMOTE_PORT, DLNA_PORT = 60030, 38400
_ID = b"ID: 93901743\r\n\r\n\0"
_RC = "urn:schemas-upnp-org:service:RenderingControl:1"
_ENVELOPE = (
    '<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
    's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:{0} xmlns:u="' + _RC + '">'
    "<InstanceID>0</InstanceID><Channel>Master</Channel>{1}</u:{0}></s:Body></s:Envelope>"
)
NO_ANSWER = (aiohttp.ClientError, asyncio.TimeoutError, OSError)


class _Udp(asyncio.DatagramProtocol):
    """One UDP conversation with the TV."""

    def __init__(self, host):
        self._host, self._got = host, asyncio.Queue()

    def connection_made(self, transport):
        self._transport = transport

    def datagram_received(self, data, addr):
        if addr[0] == self._host:
            self._got.put_nowait(data)

    def send(self, data, port):
        self._transport.sendto(data, (self._host, port))

    async def answer(self, wait=1.0):
        async with asyncio.timeout(wait):
            return await self._got.get()

    async def port(self):
        """The port number in the next answer that has one."""
        while not (found := re.search(rb"PORT:\s*(\d+)", await self.answer())):
            pass
        return int(found[1])

    def close(self):
        self._transport.close()


def key_message(key):
    k = key.encode()
    fields = b"HISENSE_DELIMITER".join([b"1", b"2", b"2", k, b"10", b"0", b"0"])
    return b"CMD %06d\r\n1\r\n" % (len(k) + 129) + fields + b"\r\n\r\n\0"


class SharpTv:
    def __init__(self, session, host, mac):
        self._session, self.host, self.mac = session, host, mac
        self._one = asyncio.Lock()   # one button at a time

    async def _open(self):
        loop = asyncio.get_running_loop()
        return (await loop.create_datagram_endpoint(lambda: _Udp(self.host), local_addr=("0.0.0.0", 0)))[1]

    async def _connect(self):
        """The three-step hello. Returns the port that takes button presses."""
        cm = await self._open()
        try:
            cm.send(b"CTCREATE\r\n" + _ID, REMOTE_PORT)
            ct_port = await cm.port()
        finally:
            cm.close()
        ct = await self._open()
        try:
            ct.send(b"SUS\0", ct_port)
            ct.send(b"CTCREATE\r\nMAC: appmac_appmac_app\r\nVERSION: 0001\r\n\r\n\0", ct_port)
            await ct.answer()
            ct.send(b"CCCREATE\r\n" + _ID, ct_port)
            return await ct.port()
        finally:
            ct.close()

    async def press(self, key):
        """Press a button. Only the hello is repeated when the TV misses it, never the press itself."""
        if not re.fullmatch(r"KEY_[A-Z0-9]+", key):
            raise ValueError(f"not a button: {key}")
        async with self._one:
            for attempt in range(3):
                try:
                    port = await self._connect()
                    break
                except TimeoutError:
                    if attempt == 2:
                        raise
            cc = await self._open()
            try:
                cc.send(b"SUS\0", port)
                await asyncio.sleep(0.05)
                cc.send(key_message(key), port)
                try:
                    await cc.answer(0.5)
                except TimeoutError:
                    _LOGGER.debug("The TV didn't confirm %s", key)
            finally:
                cc.close()

    async def _ask(self, action, extra=""):
        async with self._session.post(
            f"http://{self.host}:{DLNA_PORT}/upnp/control/mingusrcr",
            data=_ENVELOPE.format(action, extra).encode(),
            headers={"Content-Type": 'text/xml; charset="utf-8"', "SOAPACTION": f'"{_RC}#{action}"'},
            timeout=aiohttp.ClientTimeout(total=3),
        ) as r:
            text = await r.text()
            if r.status != 200:
                raise OSError(f"{action}: status {r.status}")
            return text

    async def _number(self, action):
        found = re.search(r"<Current\w+>(\d+)<", await self._ask(action))
        if not found:
            raise OSError(f"{action}: no number in the answer")
        return int(found[1])

    async def status(self):
        """(volume 0-100, muted). Raises one of NO_ANSWER while the TV is off."""
        return await self._number("GetVolume"), bool(await self._number("GetMute"))

    async def set_volume(self, volume):
        await self._ask("SetVolume", f"<DesiredVolume>{max(0, min(100, int(volume)))}</DesiredVolume>")

    async def set_mute(self, muted):
        await self._ask("SetMute", f"<DesiredMute>{int(muted)}</DesiredMute>")

    async def wake(self):
        """Wake-on-LAN, to everyone and to the TV itself, twice (Wi-Fi drops some); Power repeats it until the TV is on."""
        packet = b"\xff" * 6 + bytes.fromhex(re.sub(r"[^0-9a-fA-F]", "", self.mac)) * 16
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setblocking(False)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            for _ in range(2):
                for to in ("255.255.255.255", self.host.rsplit(".", 1)[0] + ".255", self.host):
                    try:
                        s.sendto(packet, (to, 9))
                    except OSError as err:
                        _LOGGER.debug("Wake-on-LAN to %s: %s", to, err)
                await asyncio.sleep(0.1)

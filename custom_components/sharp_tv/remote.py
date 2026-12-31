"""The remote. Commands are the TV's own button names: KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_OK, KEY_RETURNS (back),
KEY_HOME, KEY_MENU, KEY_SOURCES, KEY_PLAY, KEY_PAUSE, KEY_0 ... KEY_9, KEY_CHANNELUP, KEY_CHANNELDOWN and so on."""
import asyncio

from homeassistant.components.remote import ATTR_DELAY_SECS, ATTR_NUM_REPEATS, DEFAULT_DELAY_SECS, RemoteEntity
from homeassistant.exceptions import ServiceValidationError

from . import SharpEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([SharpRemote(entry.runtime_data, "remote")])


class SharpRemote(SharpEntity, RemoteEntity):
    @property
    def is_on(self) -> bool:
        return self.coordinator.is_on

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.turn_on()

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.turn_off()

    async def async_send_command(self, command, **kwargs) -> None:
        keys = list(command) * kwargs.get(ATTR_NUM_REPEATS, 1)
        for i, key in enumerate(keys):
            if i:
                await asyncio.sleep(kwargs.get(ATTR_DELAY_SECS, DEFAULT_DELAY_SECS))
            try:
                await self.coordinator.run(self.coordinator.tv.press(key))
            except ValueError as err:
                raise ServiceValidationError(str(err)) from err

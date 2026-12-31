"""Sharp TV made by Hisense: on/off, volume and a remote over the home network. No internet, no app."""
import asyncio
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_MAC, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator
from homeassistant.util import slugify

from .const import CHECK_SECONDS, DOMAIN
from .power import Power
from .tv import NO_ANSWER, SharpTv

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.MEDIA_PLAYER, Platform.REMOTE]


class SharpCoordinator(DataUpdateCoordinator):
    """data = (volume, muted) while the TV answers, None while it doesn't."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=entry.title, update_interval=timedelta(seconds=CHECK_SECONDS))
        self.tv = SharpTv(async_get_clientsession(hass), entry.data[CONF_HOST], entry.data[CONF_MAC])
        self._misses = 0
        self.power = Power(
            self._is_up, self.tv.wake, self._run_off_script, self.async_update_listeners,
            lambda work: entry.async_create_background_task(hass, work, f"{DOMAIN} power"),
        )
        entry.async_on_unload(self.power.stop)

    @property
    def is_on(self) -> bool:
        """What was just asked for counts at once; after that, what the TV says."""
        return self.data is not None if self.power.wanted is None else self.power.wanted

    async def _async_update_data(self):
        try:
            status = await self.tv.status()
        except NO_ANSWER:
            self._misses += 1
            return self.data if self._misses < 2 else None   # one lost answer isn't "off"
        self._misses = 0
        return status

    async def _is_up(self) -> bool:
        """Asked every second while the TV is turning on or off."""
        try:
            async with asyncio.timeout(1.5):
                status = await self.tv.status()
        except NO_ANSWER:
            self._misses, status = 2, None
        else:
            self._misses = 0
        self.async_set_updated_data(status)
        return status is not None

    async def run(self, action, reread: bool = False) -> None:
        """Do something on the TV, and read its volume again if that may have changed."""
        try:
            await action
        except NO_ANSWER as err:
            raise HomeAssistantError("The TV didn't answer. Is it on?") from err
        if reread:
            await self.async_refresh()

    async def turn_on(self) -> None:
        self.power.ask(True)

    async def turn_off(self) -> None:
        """The TV ignores every power button sent over Wi-Fi, so a script does it: script.<name>_turn_off.
        Change what that script does (Alexa routine, infrared...) in Home Assistant; no code or restart needed."""
        if not self.is_on:
            return
        if not self.hass.services.has_service("script", self._off_script):
            raise HomeAssistantError(f"This TV can't be turned off over Wi-Fi. Make script.{self._off_script} to do it another way.")
        self.power.ask(False)

    @property
    def _off_script(self) -> str:
        return f"{slugify(self.config_entry.title)}_turn_off"

    async def _run_off_script(self) -> None:
        try:
            await self.hass.services.async_call("script", self._off_script, blocking=True)
        except HomeAssistantError as err:
            _LOGGER.warning("Turning %s off: %s", self.name, err)


class SharpEntity(CoordinatorEntity[SharpCoordinator]):
    _attr_has_entity_name = True
    _attr_name = None

    def __init__(self, coordinator: SharpCoordinator, kind: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id}_{kind}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            connections={(CONNECTION_NETWORK_MAC, entry.unique_id)},
            manufacturer="Sharp (Hisense)", name=entry.title,
        )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    entry.runtime_data = SharpCoordinator(hass, entry)
    await entry.runtime_data.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

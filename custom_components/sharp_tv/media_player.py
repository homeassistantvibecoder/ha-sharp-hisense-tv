"""The TV: on or off, volume, mute."""
from homeassistant.components.media_player import MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState

from . import SharpEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([SharpMediaPlayer(entry.runtime_data, "tv")])


class SharpMediaPlayer(SharpEntity, MediaPlayerEntity):
    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_supported_features = (
        MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_STEP | MediaPlayerEntityFeature.VOLUME_MUTE
    )

    @property
    def state(self):
        return MediaPlayerState.ON if self.coordinator.is_on else MediaPlayerState.OFF

    @property
    def volume_level(self):
        return self.coordinator.data[0] / 100 if self.coordinator.data else None

    @property
    def is_volume_muted(self):
        return self.coordinator.data[1] if self.coordinator.data else None

    async def async_turn_on(self) -> None:
        await self.coordinator.turn_on()

    async def async_turn_off(self) -> None:
        await self.coordinator.turn_off()

    async def async_set_volume_level(self, volume: float) -> None:
        await self.coordinator.run(self.coordinator.tv.set_volume(round(volume * 100)), reread=True)

    async def async_mute_volume(self, mute: bool) -> None:
        await self.coordinator.run(self.coordinator.tv.set_mute(mute), reread=True)

    async def async_volume_up(self) -> None:
        await self.coordinator.run(self.coordinator.tv.press("KEY_VOLUMEUP"), reread=True)

    async def async_volume_down(self) -> None:
        await self.coordinator.run(self.coordinator.tv.press("KEY_VOLUMEDOWN"), reread=True)

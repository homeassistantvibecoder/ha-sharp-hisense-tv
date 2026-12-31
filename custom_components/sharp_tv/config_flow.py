"""The setup form: the TV's address on the home network."""
import re

import probatio

from homeassistant.config_entries import ConfigFlow
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_NAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac

from .const import DOMAIN
from .tv import NO_ANSWER, SharpTv


class SharpTvFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        old = user_input or {}
        if user_input is not None:
            mac = format_mac(user_input[CONF_MAC].strip())
            if not re.fullmatch(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", mac):
                errors[CONF_MAC] = "bad_mac"
            else:
                try:
                    await SharpTv(async_get_clientsession(self.hass), user_input[CONF_HOST], mac).status()
                except NO_ANSWER:
                    errors["base"] = "cannot_connect"
                else:
                    await self.async_set_unique_id(mac)
                    self._abort_if_unique_id_configured(updates={CONF_HOST: user_input[CONF_HOST]})
                    return self.async_create_entry(title=user_input[CONF_NAME], data={CONF_HOST: user_input[CONF_HOST], CONF_MAC: mac})
        return self.async_show_form(step_id="user", errors=errors, data_schema=probatio.Schema({
            probatio.Required(CONF_NAME, default=old.get(CONF_NAME, "Sharp TV")): str,
            probatio.Required(CONF_HOST, default=old.get(CONF_HOST, "")): str,
            probatio.Required(CONF_MAC, default=old.get(CONF_MAC, "")): str,
        }))

    async def async_step_dhcp(self, discovery_info):
        """The router gave the TV another address: follow it."""
        await self.async_set_unique_id(format_mac(discovery_info.macaddress))
        self._abort_if_unique_id_configured(updates={CONF_HOST: discovery_info.ip})
        return self.async_abort(reason="not_set_up")

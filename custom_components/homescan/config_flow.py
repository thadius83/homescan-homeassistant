"""Setting HomeScan up. Home Assistant only lets admins do this."""

from typing import Any

import probatio
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.selector import SelectOptionDict, SelectSelector, SelectSelectorConfig, SelectSelectorMode

from .const import CONF_USER_ID, DOMAIN


class HomeScanConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pick the user the phone signs in as."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Set HomeScan up."""
        if user_input is not None:
            return self.async_create_entry(title="HomeScan", data=user_input)
        return self.async_show_form(step_id="user", data_schema=await self._users())

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the user. The plan stays."""
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            return self.async_update_reload_and_abort(entry, data=user_input)
        return self.async_show_form(step_id="reconfigure", data_schema=await self._users(entry.data[CONF_USER_ID], entry.data.get("allow_changes", False)))

    async def _users(self, chosen: str | None = None, allow: bool = False) -> probatio.Schema:
        """Return a list of the people who can sign in, ordinary users first."""
        users = [user for user in await self.hass.auth.async_get_users() if user.is_active and not user.system_generated]
        users.sort(key=lambda user: (user.is_admin, (user.name or "").casefold()))
        options = [
            SelectOptionDict(
                value=user.id, label=f"{user.name or 'No name'} (admin)" if user.is_admin else user.name or "No name"
            )
            for user in users
        ]
        key = probatio.Required(CONF_USER_ID)
        # A user who has since been deleted can't be the default.
        if chosen in {user.id for user in users}:
            key = probatio.Required(CONF_USER_ID, default=chosen)
        return probatio.Schema({
            key: SelectSelector(SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)),
            probatio.Optional("allow_changes", default=allow): bool,
        })

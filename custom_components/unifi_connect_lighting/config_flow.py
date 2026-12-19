"""Set up a UniFi OS console using a dedicated local-only account."""

from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import (
    AuthenticationError,
    ConnectClient,
    ConnectError,
    ConnectPermissionError,
    ConsoleCertificateError,
    ConsoleRedirectError,
    InvalidHost,
    normalize_origin,
)
from .const import CONF_VERIFY_SSL, DOMAIN


def _schema(*, reauth: bool = False) -> vol.Schema:
    fields: dict[Any, Any] = {
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        ),
    }
    if not reauth:
        fields = {
            vol.Required(CONF_HOST): str,
            **fields,
            vol.Optional(CONF_VERIFY_SSL, default=True): bool,
        }
    return vol.Schema(fields)


class ConnectConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Validate login and inventory access without sending device commands."""

    VERSION = 1
    MINOR_VERSION = 2

    async def _validate(self, data: dict[str, Any]) -> tuple[str | None, str | None]:
        try:
            origin = normalize_origin(data[CONF_HOST])
        except InvalidHost:
            return None, "invalid_host"
        verify = data.get(CONF_VERIFY_SSL, True)
        session = async_create_clientsession(
            self.hass,
            verify_ssl=verify,
            auto_cleanup=False,
            cookie_jar=aiohttp.CookieJar(unsafe=True),
            trust_env=False,
        )
        try:
            client = ConnectClient(
                session,
                origin,
                data[CONF_USERNAME],
                data[CONF_PASSWORD],
                verify_ssl=verify,
            )
            await client.get_devices()
        except AuthenticationError:
            return None, "invalid_auth"
        except ConnectPermissionError:
            return None, "no_permission"
        except ConsoleRedirectError:
            return None, "console_redirect"
        except ConsoleCertificateError:
            return None, "certificate_error"
        except ConnectError:
            return None, "cannot_connect"
        finally:
            # HA's helper shares connectors. Detach this temporary session only.
            session.detach()
        return origin, None

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            origin, error = await self._validate(user_input)
            if error:
                errors["base"] = error
            else:
                assert origin is not None
                await self.async_set_unique_id(origin)
                self._abort_if_unique_id_configured()
                data = {**user_input, CONF_HOST: origin}
                return self.async_create_entry(title=f"UniFi Lighting ({origin})", data=data)
        return self.async_show_form(step_id="user", data_schema=_schema(), errors=errors)

    async def async_step_reauth(self, entry_data: dict[str, Any]):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            updated_data = {**entry.data, **user_input}
            _, error = await self._validate(updated_data)
            if error:
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(entry, data_updates=updated_data)
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=_schema(reauth=True), errors=errors
        )

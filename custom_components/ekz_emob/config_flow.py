"""Config flow for EKZ E-Mobilität."""

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    EkzEmobApiClient,
    EkzEmobAuthError,
    EkzEmobConnectionError,
    normalize_token,
)
from .const import CONF_API_TOKEN, DOMAIN
from .models import ChargeBox

TOKEN_SCHEMA = vol.Schema({vol.Required(CONF_API_TOKEN): str})
PORTAL_PLACEHOLDERS = {"portal_url": "https://emob.ekz.ch"}


class EkzEmobConfigFlow(ConfigFlow, domain=DOMAIN):  # type: ignore[call-arg]
    """Handle config and reauthentication flows for EKZ E-Mobilität."""

    VERSION = 1

    async def _validate_token(
        self,
        raw_token: str,
    ) -> tuple[str, tuple[ChargeBox, ...], str | None]:
        token = normalize_token(raw_token)
        session = async_get_clientsession(self.hass)
        client = EkzEmobApiClient(session=session, token=token)
        try:
            boxes = await client.get_charge_boxes()
        except EkzEmobAuthError:
            return token, (), "invalid_auth"
        except EkzEmobConnectionError:
            return token, (), "cannot_connect"
        if not boxes:
            return token, (), "no_stations"
        return token, boxes, None

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle the initial token setup step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            token, boxes, error = await self._validate_token(user_input[CONF_API_TOKEN])
            if error:
                errors["base"] = error
            else:
                primary = boxes[0]
                await self.async_set_unique_id(primary.charge_box_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=primary.name or primary.charge_box_id,
                    data={CONF_API_TOKEN: token},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=TOKEN_SCHEMA,
            description_placeholders=PORTAL_PLACEHOLDERS,
            errors=errors,
        )

    async def async_step_reauth(
        self,
        _entry_data: Mapping[str, Any],
    ) -> ConfigFlowResult:
        """Start reauthentication when the API token is rejected."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Accept a fresh API token for an existing config entry."""
        errors: dict[str, str] = {}
        if user_input is not None:
            token, _boxes, error = await self._validate_token(
                user_input[CONF_API_TOKEN]
            )
            if error:
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(),
                    data_updates={CONF_API_TOKEN: token},
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=TOKEN_SCHEMA,
            description_placeholders=PORTAL_PLACEHOLDERS,
            errors=errors,
        )

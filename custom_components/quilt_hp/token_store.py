"""HA-backed token store for the Quilt Heat Pump integration."""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Callable
import logging
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from quilt_hp.tokens import CachedTokens

from .const import CONF_EMAIL, DOMAIN

_LOGGER = logging.getLogger(__name__)

_STORE_KEY: str = "quilt_hp_tokens"
_STORE_VERSION: int = 1
_DATA_TOKEN_STORE: HassKey[HATokenStore] = HassKey(f"{DOMAIN}_token_store")
# Emails whose tokens an in-progress config flow holds, with a count per flow.
_DATA_FLOW_HOLDS: HassKey[Counter[str]] = HassKey(f"{DOMAIN}_flow_token_holds")


class HATokenStore:
    """``TokenStore`` backed by Home Assistant's async persistent JSON storage.

    Tokens are keyed by email address so multiple accounts can coexist in a
    single HA installation.

    A write lock serialises concurrent ``save()`` calls to prevent one coroutine
    from overwriting another's changes when two accounts authenticate at the
    same time. The lock only covers callers sharing an instance, so obtain the
    store with ``get_token_store`` rather than constructing it.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the token store."""
        # Typed as `Any` (rather than `dict[str, Any]`) so load()/delete() can
        # defensively validate the on-disk shape at runtime instead of the
        # type checker assuming it is always already a well-formed dict.
        self._store: Store[Any] = Store(hass, _STORE_VERSION, _STORE_KEY)
        self._write_lock: asyncio.Lock = asyncio.Lock()

    async def load(self, email: str) -> CachedTokens | None:
        """Load cached tokens for *email*, or ``None`` if not present."""
        data = await self._store.async_load() or {}
        if not isinstance(data, dict):
            _LOGGER.warning(
                "Malformed token cache (expected a mapping); will re-authenticate"
            )
            return None
        entry = data.get(email)
        if entry is None:
            return None
        try:
            return CachedTokens(
                id_token=entry["id_token"],
                refresh_token=entry["refresh_token"],
                expires_at=entry["expires_at"],
            )
        except KeyError, TypeError, AttributeError, ValueError:
            _LOGGER.warning("Malformed token cache entry; will re-authenticate")
            return None

    async def save(self, email: str, tokens: CachedTokens) -> None:
        """Persist *tokens* for *email*."""
        async with self._write_lock:
            data: dict[str, Any] = await self._store.async_load() or {}
            data[email] = {
                "id_token": tokens.id_token,
                "refresh_token": tokens.refresh_token,
                "expires_at": tokens.expires_at,
            }
            await self._store.async_save(data)

    async def delete(
        self, email: str, *, keep_if: Callable[[], bool] | None = None
    ) -> None:
        """Remove any cached tokens for *email*.

        *keep_if* is checked under the write lock, immediately before removal:
        if it returns True the tokens are kept. Ownership can change while the
        delete waits for the lock, so a check made before calling is stale.
        """
        async with self._write_lock:
            data = await self._store.async_load() or {}
            if not isinstance(data, dict):
                _LOGGER.warning(
                    "Malformed token cache (expected a mapping); clearing store"
                )
                await self._store.async_remove()
                return
            if email not in data:
                return
            if keep_if is not None and keep_if():
                return
            del data[email]
            if data:
                await self._store.async_save(data)
            else:
                await self._store.async_remove()


@callback
def get_token_store(hass: HomeAssistant) -> HATokenStore:
    """Return the token store shared by every config entry and flow.

    Each ``save()``/``delete()`` is a load-modify-save of the whole file, so
    separate instances (each with its own lock) could interleave and drop
    another account's tokens.
    """
    if (store := hass.data.get(_DATA_TOKEN_STORE)) is None:
        store = hass.data[_DATA_TOKEN_STORE] = HATokenStore(hass)
    return store


def _flow_holds(hass: HomeAssistant) -> Counter[str]:
    if (holds := hass.data.get(_DATA_FLOW_HOLDS)) is None:
        holds = hass.data[_DATA_FLOW_HOLDS] = Counter()
    return holds


@callback
def hold_tokens(hass: HomeAssistant, email: str) -> None:
    """Mark *email*'s tokens as needed by an in-progress config flow.

    Login saves tokens before any entry owns them, so two flows for one
    account share them; one flow's cleanup must not delete them from under the
    other. Pair every call with ``release_tokens``.
    """
    _flow_holds(hass)[email] += 1


@callback
def release_tokens(hass: HomeAssistant, email: str) -> None:
    """Drop one config flow's hold on *email*'s tokens."""
    holds = _flow_holds(hass)
    holds[email] -= 1
    if holds[email] <= 0:
        del holds[email]


async def async_delete_unused_tokens(
    hass: HomeAssistant, email: str, *, ignore_entry_id: str | None = None
) -> None:
    """Delete *email*'s cached tokens unless something still needs them.

    Multiple homes on one account share credentials, so tokens survive until
    the last entry for the email is gone and no in-progress config flow holds
    them. *ignore_entry_id* excludes an entry that is being removed.
    """

    def _in_use() -> bool:
        if _flow_holds(hass)[email] > 0:
            return True
        return any(
            entry.entry_id != ignore_entry_id and entry.data.get(CONF_EMAIL) == email
            for entry in hass.config_entries.async_entries(DOMAIN)
        )

    await get_token_store(hass).delete(email, keep_if=_in_use)

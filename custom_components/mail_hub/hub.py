"""Central MailHubRegistry aggregating all configured Mail Hub accounts."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from .const import BODY_CACHE_TTL_SECONDS, DEFAULT_FOLDER, DOMAIN, SEARCH_PRESETS
from .exceptions import MailNotFoundError
from .models import MailMessageDetail, MailMessageSummary

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import MailAccountCoordinator


class MailHubRegistry:
    """In-memory hub unifying unread mail, search, and on-demand body caching."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._accounts: dict[str, MailAccountCoordinator] = {}
        self._body_cache: dict[tuple[str, str], tuple[float, MailMessageDetail]] = {}

    def register(self, entry_id: str, coordinator: MailAccountCoordinator) -> None:
        """Register an active account coordinator."""
        self._accounts[entry_id] = coordinator

    def unregister(self, entry_id: str) -> None:
        """Remove an unloaded account coordinator and evict cached bodies."""
        self._accounts.pop(entry_id, None)
        stale_keys = [k for k in self._body_cache if k[0] == entry_id]
        for key in stale_keys:
            self._body_cache.pop(key, None)

    def get_coordinator(self, account_id: str) -> MailAccountCoordinator:
        """Return coordinator for account_id or raise MailNotFoundError."""
        coord = self._accounts.get(account_id)
        if coord is None:
            raise MailNotFoundError(f"Mail account {account_id} not found")
        return coord

    def all_coordinators(self) -> list[MailAccountCoordinator]:
        """Return all registered account coordinators."""
        return list(self._accounts.values())

    def list_accounts(self) -> list[dict[str, Any]]:
        """Return summary metadata for every configured mail account."""
        items: list[dict[str, Any]] = []
        for entry_id, coord in self._accounts.items():
            st = coord.state
            ka = st.keepalive
            items.append(
                {
                    "account_id": entry_id,
                    "label": coord.config_entry.title,
                    "provider": coord.provider_id,
                    "status": st.status,
                    "unread_count": st.unread_count,
                    "auth_required": st.auth_required,
                    "last_sync": st.last_sync.isoformat() if st.last_sync else None,
                    "scan_interval_minutes": coord.scan_interval_minutes,
                    "keepalive_enabled": coord.keepalive_enabled,
                    "active_days_this_month": ka.active_days_this_month,
                    "monthly_target_days": ka.monthly_target_days,
                    "last_keepalive": (
                        ka.last_activity.isoformat() if ka.last_activity else None
                    ),
                    "last_keepalive_mail": (
                        ka.last_mail_sent.isoformat() if ka.last_mail_sent else None
                    ),
                }
            )
        return items

    def list_unread(
        self,
        *,
        account_id: str | None = None,
        search: str = "",
        preset: str = "",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Aggregate cached unread message summaries across all (or one) account."""
        terms = [t.lower() for t in (search or "").split() if t.strip()]
        preset_words = SEARCH_PRESETS.get(preset.lower(), ()) if preset else ()
        coordinators = (
            [self.get_coordinator(account_id)]
            if account_id
            else self.all_coordinators()
        )
        rows: list[MailMessageSummary] = []
        for coord in coordinators:
            for msg in coord.state.messages:
                haystack = f"{msg.subject} {msg.sender} {msg.snippet}".lower()
                if terms and not all(t in haystack for t in terms):
                    continue
                if preset_words and not any(w in haystack for w in preset_words):
                    continue
                rows.append(msg)
        rows.sort(key=lambda m: m.date or "", reverse=True)
        return [m.to_dict() for m in rows[: max(limit, 1)]]

    async def async_get_message(
        self, account_id: str, uid: str, *, folder: str = DEFAULT_FOLDER
    ) -> dict[str, Any]:
        """Fetch full sanitized message detail with 5-minute TTL caching."""
        cache_key = (account_id, uid)
        now_mono = time.monotonic()
        cached = self._body_cache.get(cache_key)
        if cached and (now_mono - cached[0]) < BODY_CACHE_TTL_SECONDS:
            return cached[1].to_dict()
        coord = self.get_coordinator(account_id)
        detail = await coord.provider.async_get_message(uid, folder=folder)
        self._body_cache[cache_key] = (now_mono, detail)
        return detail.to_dict()

    async def async_mark_read(
        self, account_id: str, uid: str, *, is_read: bool = True
    ) -> bool:
        """Mark a message read/unread and update cached unread list immediately."""
        coord = self.get_coordinator(account_id)
        ok = await coord.provider.async_mark_read(
            uid, is_read=is_read, folder=coord.folder
        )
        if ok:
            if is_read:
                coord.state.messages = [m for m in coord.state.messages if m.uid != uid]
                coord.state.unread_count = len(coord.state.messages)
            self._body_cache.pop((account_id, uid), None)
            coord.async_set_updated_data(coord.state)
        return ok

    async def async_delete_message(self, account_id: str, uid: str) -> bool:
        """Delete/trash a message and remove it from cached unread list."""
        coord = self.get_coordinator(account_id)
        ok = await coord.provider.async_delete_message(uid, folder=coord.folder)
        if ok:
            coord.state.messages = [m for m in coord.state.messages if m.uid != uid]
            coord.state.unread_count = len(coord.state.messages)
            self._body_cache.pop((account_id, uid), None)
            coord.async_set_updated_data(coord.state)
        return ok

    async def async_search_messages(
        self,
        *,
        account_id: str | None = None,
        query: str = "",
        preset: str = "",
        since_days: int = 30,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Run live search across all (or one) accounts for services, MCP & Finance Hub."""
        coordinators = (
            [self.get_coordinator(account_id)]
            if account_id
            else self.all_coordinators()
        )
        found: list[MailMessageSummary] = []
        for coord in coordinators:
            matches = await coord.provider.async_search_messages(
                query=query,
                preset=preset,
                since_days=since_days,
                limit=limit,
                folder=coord.folder,
            )
            found.extend(matches)
        found.sort(key=lambda m: m.date or "", reverse=True)
        return [m.to_dict() for m in found[: max(limit, 1)]]


def get_hub(hass: HomeAssistant) -> MailHubRegistry:
    """Return (creating if needed) the singleton MailHubRegistry on hass.data."""
    bucket = hass.data.setdefault(DOMAIN, {})
    hub = bucket.get("hub")
    if not isinstance(hub, MailHubRegistry):
        hub = MailHubRegistry(hass)
        bucket["hub"] = hub
    return hub

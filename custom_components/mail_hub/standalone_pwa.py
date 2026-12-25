"""HTTP views for the Mail Hub panel assets, standalone PWA, and REST API."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import DOMAIN, PWA_URL_PREFIX
from .exceptions import MailHubError
from .hub import get_hub

_REGISTERED_KEY = "_mail_hub_http_registered"
_STATIC_DIR = Path(__file__).parent / "static"

_PWA_MANIFEST = {
    "name": "Mail Hub — Unified Unread Inbox",
    "short_name": "Mail Hub",
    "start_url": f"{PWA_URL_PREFIX}/",
    "display": "standalone",
    "background_color": "#0f172a",
    "theme_color": "#1c449b",
}

_PWA_SW = (
    "self.addEventListener('install', e => self.skipWaiting());"
    "self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));"
)


class MailHubPanelAssetView(HomeAssistantView):
    """Serve static assets for the embedded Mail Hub panel."""

    url = "/api/mail_hub/static/{filename:.+}"
    name = "api:mail_hub:static"
    requires_auth = False

    async def get(self, request: web.Request, filename: str) -> web.Response:
        safe = (_STATIC_DIR / filename).resolve()
        if not safe.is_relative_to(_STATIC_DIR.resolve()) or not safe.is_file():
            return web.Response(status=404, text="Not found")
        content_type = (
            "application/javascript"
            if safe.suffix == ".js"
            else "text/css"
            if safe.suffix == ".css"
            else "application/json"
            if safe.suffix == ".json"
            else "application/octet-stream"
        )
        return web.Response(body=safe.read_bytes(), content_type=content_type)


class MailHubPwaView(HomeAssistantView):
    """Serve the standalone installable Mail Hub Unread Inbox PWA."""

    url = f"{PWA_URL_PREFIX}/{{tail:.*}}"
    name = "mail_hub:pwa"
    requires_auth = False

    async def get(self, request: web.Request, tail: str = "") -> web.Response:
        if tail == "manifest.json":
            return web.Response(
                text=json.dumps(_PWA_MANIFEST), content_type="application/manifest+json"
            )
        if tail == "sw.js":
            return web.Response(text=_PWA_SW, content_type="application/javascript")
        html_path = _STATIC_DIR / "pwa" / "index.html"
        if html_path.is_file():
            return web.Response(
                text=html_path.read_text(encoding="utf-8"), content_type="text/html"
            )
        return web.Response(status=404, text="PWA bundle missing")


class MailHubRestApiView(HomeAssistantView):
    """Authenticated REST API (/api/mail_hub/v1/{action}) for Hermes & scripts."""

    url = "/api/mail_hub/v1/{action}"
    name = "api:mail_hub:v1"
    requires_auth = True

    async def get(self, request: web.Request, action: str) -> web.Response:
        hass: HomeAssistant = request.app["hass"]
        hub = get_hub(hass)
        try:
            if action == "accounts":
                return web.json_response({"accounts": hub.list_accounts()})
            if action == "unread":
                items = hub.list_unread(
                    account_id=request.query.get("account_id") or None,
                    search=request.query.get("search", ""),
                    preset=request.query.get("preset", ""),
                    limit=int(request.query.get("limit", "50")),
                )
                return web.json_response({"count": len(items), "messages": items})
            if action == "search":
                items = await hub.async_search_messages(
                    account_id=request.query.get("account_id") or None,
                    query=request.query.get("query", ""),
                    preset=request.query.get("preset", ""),
                    since_days=int(request.query.get("since_days", "30")),
                    limit=int(request.query.get("limit", "50")),
                )
                return web.json_response({"count": len(items), "messages": items})
            return web.json_response({"error": f"Unknown action: {action}"}, status=404)
        except MailHubError as err:
            return web.json_response({"error": str(err)}, status=400)


def async_register_http_views(hass: HomeAssistant) -> None:
    """Register Mail Hub HTTP views and standalone PWA routes once."""
    if not hasattr(hass, "http"):
        return
    bucket: dict[str, Any] = hass.data.setdefault(DOMAIN, {})
    if bucket.get(_REGISTERED_KEY):
        return
    hass.http.register_view(MailHubPanelAssetView())
    hass.http.register_view(MailHubPwaView())
    hass.http.register_view(MailHubRestApiView())
    bucket[_REGISTERED_KEY] = True

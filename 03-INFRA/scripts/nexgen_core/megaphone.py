"""The megaphone: the single notification and alert surface for NeXgen Engine v2.

Contract invariant 7:
There exists exactly one alert surface, with debounce, consistent formatting,
and transport fallback.
No component notifies on its own.

The transports, in order: Telegram direct, a generic webhook, then the desktop.
"""
from __future__ import annotations

import html
import json
import logging
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from nexgen_core import notify
from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_state_dir

STATE_FILE_NAME = "agent-healthcheck.state"
DEFAULT_DEBOUNCE_HOURS = 4.0

logger = logging.getLogger(__name__)


class Megaphone:
    """Unified manager for human notifications and alerts."""

    def __init__(self, state_dir: Path | None = None) -> None:
        self.state_dir = resolve_state_dir(override=state_dir)
        self.state_file = self.state_dir / STATE_FILE_NAME

    def _load_state(self) -> dict[str, Any]:
        if not self.state_file.is_file():
            return {}
        try:
            return json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:  # noqa: BLE001 - corrupt state resets debounce, never crashes alerts
            logger.debug("ignoring corrupt megaphone state %s (%s)", self.state_file, type(exc).__name__)
            return {}

    def _save_state(self, state: dict[str, Any]) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        atomic_write_text(self.state_file, json.dumps(state, indent=2))

    def should_notify(self, alert_key: str, debounce_hours: float = DEFAULT_DEBOUNCE_HOURS) -> bool:
        """Checks whether the alert should be sent, or is within its debounce window."""
        state = self._load_state()
        last_sent = state.get(alert_key, 0.0)
        now = time.time()
        if now - last_sent < debounce_hours * 3600:
            return False
        return True

    def mark_notified(self, alert_key: str) -> None:
        """Records that the alert was sent, for debounce purposes."""
        state = self._load_state()
        state[alert_key] = time.time()
        self._save_state(state)

    def send_alert(self, title: str, message: str, action: str | None = None, alert_key: str | None = None) -> bool:
        """Sends an alert through whichever channel can carry it.

        Returns True when the alert was delivered OR deliberately suppressed
        by debounce (both mean "handled, do not retry"): only an undelivered
        alert with no channel at all returns False. Callers must not read
        True as proof of delivery to a phone screen.

        The transport order lives in `_deliver`: one transport ends the chain,
        and only when none of them can carry the alert does the log keep it.
        """
        key = alert_key or f"{title}:{message[:50]}"
        if not self.should_notify(key):
            return True

        sent = self._deliver(title, message, action)
        if sent:
            self.mark_notified(key)
        else:
            # Nothing could carry it. The log is the last place it can exist,
            # and staying silent here is how an alert disappears completely.
            logger.warning("alert not delivered: %s — %s", title, message)
        return sent

    def _deliver(self, title: str, message: str, action: str | None) -> bool:
        """The transport order: the desktop is the last resort, when no remote one carried the alert."""
        sent = False

        # 1. Telegram direct.
        bot_token = os.environ.get("TELEGRAM_BOT_TOKEN")
        chat_id = os.environ.get("TELEGRAM_CHAT_ID")
        if bot_token and chat_id:
            sent = self._send_telegram(bot_token, chat_id, self._html_text(title, message, action))

        # 2. Generic webhook: one alert, every surface the person configured.
        webhook_url = os.environ.get("AGENT_ALERT_WEBHOOK_URL")
        if webhook_url:
            sent = self._send_webhook(webhook_url, {"title": title, "message": message, "action": action}) or sent

        # 3. The screen in front of the person. Last, because a message that
        # reached their phone does not need a toast too.
        if not sent and notify.desktop_is_available():
            body = message if not action else f"{message}\n\n{t('Action required:')} {action}"
            sent = notify.send_desktop(title, body)
        return sent

    def _html_text(self, title: str, message: str, action: str | None) -> str:
        """The alert as Telegram renders it: escaped, with the markup it reads."""
        text = f"🚨 <b>{html.escape(title)}</b>\n\n{html.escape(message)}"
        if action:
            text += f"\n\n👉 <b>{t('Action required:')}</b>\n<code>{html.escape(action)}</code>"
        return text

    def _send_telegram(self, token: str, chat_id: str, text: str) -> bool:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        payload = json.dumps({"chat_id": chat_id, "text": text, "parse_mode": "HTML"}).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status == 200
        except Exception as exc:  # noqa: BLE001 - transport failure falls back to webhook/desktop, never raises
            logger.debug("telegram send failed (%s)", type(exc).__name__)
            return False

    def _send_webhook(self, url: str, data: dict[str, Any]) -> bool:
        payload = json.dumps(data).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status in (200, 201, 204)
        except Exception as exc:  # noqa: BLE001 - transport failure falls back to desktop, never raises
            logger.debug("webhook send failed (%s)", type(exc).__name__)
            return False

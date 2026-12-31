"""Rule-based alerting engine with deduplication, acknowledgement, and notifications."""

from __future__ import annotations

import json
import smtplib
import time
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Any, Callable, Awaitable
from urllib.request import Request, urlopen


@dataclass
class AlertRule:
    name: str
    metric: str  # cpu_percent | memory_percent | disk_percent
    operator: str  # gt | lt | eq
    threshold: float
    severity: str = "warning"
    sustained_seconds: int = 0
    enabled: bool = True
    # Notification targets
    webhook_url: str | None = None
    email_to: list[str] | None = None
    # runtime state
    _triggered_since: float | None = None
    _last_alert_time: float | None = field(default=None, repr=False)

    def evaluate(self, value: float | None, now: float | None = None) -> str | None:
        """Return 'triggered' / 'cleared' / None based on value and sustained rule."""
        if not self.enabled or value is None:
            return None
        now = now if now is not None else time.time()
        crossed = self._compare(value)
        if crossed:
            if self._triggered_since is None:
                self._triggered_since = now
            if self.sustained_seconds > 0:
                if now - self._triggered_since >= self.sustained_seconds:
                    return "triggered"
                return None
            return "triggered"
        else:
            self._triggered_since = None
            return "cleared"

    def _compare(self, value: float) -> bool:
        if self.operator == "gt":
            return value > self.threshold
        if self.operator == "lt":
            return value < self.threshold
        if self.operator == "eq":
            return abs(value - self.threshold) < 1e-6
        return False

    def should_alert(self, now: float | None = None, dedup_window: int = 300) -> bool:
        """True if enough time has passed since the last alert for this rule."""
        now = now if now is not None else time.time()
        if self._last_alert_time is None:
            return True
        return (now - self._last_alert_time) >= dedup_window

    def mark_alerted(self, now: float | None = None) -> None:
        self._last_alert_time = now if now is not None else time.time()


@dataclass
class AlertEvent:
    rule_name: str
    severity: str
    message: str
    metric_value: float | None
    threshold: float | None
    dedup_key: str
    webhook_url: str | None = None
    email_to: list[str] | None = None


class NotificationHandler:
    """Base class for notification handlers."""

    async def send(self, event: AlertEvent) -> None:
        raise NotImplementedError


class WebhookHandler(NotificationHandler):
    """Send alerts to a webhook URL."""

    def __init__(self, timeout: float = 5.0) -> None:
        self.timeout = timeout

    async def send(self, event: AlertEvent) -> None:
        if not event.webhook_url:
            return
        payload = {
            "rule_name": event.rule_name,
            "severity": event.severity,
            "message": event.message,
            "metric_value": event.metric_value,
            "threshold": event.threshold,
        }
        req = Request(
            event.webhook_url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urlopen(req, timeout=self.timeout)
        except Exception:
            # Silently fail - alerting should not crash the collector
            pass


class EmailHandler(NotificationHandler):
    """Send alerts via SMTP."""

    def __init__(
        self,
        smtp_host: str,
        smtp_port: int,
        username: str | None = None,
        password: str | None = None,
        from_addr: str | None = None,
        use_tls: bool = True,
    ) -> None:
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.username = username
        self.password = password
        self.from_addr = from_addr or username
        self.use_tls = use_tls

    async def send(self, event: AlertEvent) -> None:
        if not event.email_to:
            return
        if not self.from_addr:
            return

        msg = EmailMessage()
        msg["Subject"] = f"[NOVA Alert] {event.rule_name} - {event.severity.upper()}"
        msg["From"] = self.from_addr
        msg["To"] = ", ".join(event.email_to)
        msg.set_content(
            f"{event.message}\n\n"
            f"Metric: {event.metric_value}\n"
            f"Threshold: {event.threshold}\n"
            f"Severity: {event.severity}"
        )

        try:
            with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                if self.use_tls:
                    server.starttls()
                if self.username and self.password:
                    server.login(self.username, self.password)
                server.send_message(msg)
        except Exception:
            # Silently fail
            pass


class AlertingEngine:
    """Evaluates a list of rules against a metrics sample and produces alerts."""

    def __init__(self, dedup_window_seconds: int = 300) -> None:
        self.rules: list[AlertRule] = []
        self.dedup_window_seconds = dedup_window_seconds
        self.notification_handlers: list[NotificationHandler] = []

    def add_rule(self, rule: AlertRule) -> None:
        self.rules.append(rule)

    def add_notification_handler(self, handler: NotificationHandler) -> None:
        self.notification_handlers.append(handler)

    async def evaluate(self, sample: dict[str, Any], now: float | None = None) -> list[AlertEvent]:
        now = now if now is not None else time.time()
        events: list[AlertEvent] = []
        for rule in self.rules:
            value = sample.get(rule.metric)
            result = rule.evaluate(value, now=now)
            if result == "triggered" and rule.should_alert(now=now, dedup_window=self.dedup_window_seconds):
                dedup_key = f"{rule.name}:{rule.metric}"
                message = (
                    f"{rule.name}: {rule.metric} is {value:.1f} "
                    f"({rule.operator} {rule.threshold})"
                )
                event = AlertEvent(
                    rule_name=rule.name,
                    severity=rule.severity,
                    message=message,
                    metric_value=value,
                    threshold=rule.threshold,
                    dedup_key=dedup_key,
                    webhook_url=rule.webhook_url,
                    email_to=rule.email_to,
                )
                events.append(event)
                rule.mark_alerted(now=now)
        # Send notifications
        for event in events:
            for handler in self.notification_handlers:
                try:
                    await handler.send(event)
                except Exception:
                    pass
        return events

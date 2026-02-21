# Alerting on threshold breach: webhook (e.g. Slack) and optional email.
# Disabled when PERFETO_ALERT_WEBHOOK_URL and PERFETO_ALERT_EMAIL are not set.
from __future__ import annotations

import json
import logging
import os
import urllib.request
import urllib.error
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

_WEBHOOK_URL = os.environ.get("PERFETO_ALERT_WEBHOOK_URL", "").strip()
_ALERT_EMAIL = os.environ.get("PERFETO_ALERT_EMAIL", "").strip()


def _slack_message(run_id: str, workspace_id: str, report_id: Optional[str], report_url: Optional[str], reasons: list) -> Dict[str, Any]:
    text = f"*Perfeto threshold breach* (run_id: `{run_id}`, workspace: `{workspace_id}`)"
    blocks = [
        {"type": "section", "text": {"type": "mrkdwn", "text": text}},
        {"type": "section", "text": {"type": "mrkdwn", "text": "*Reasons:*\n" + "\n".join(f"• {r}" for r in reasons)}},
    ]
    if report_url:
        blocks.append({
            "type": "actions",
            "elements": [{"type": "button", "text": {"type": "plain_text", "text": "View report"}, "url": report_url}],
        })
    return {"text": text, "blocks": blocks}


def notify_threshold_breach(
    run_id: Optional[str],
    workspace_id: Optional[str],
    report_id: Optional[str],
    report_url: Optional[str],
    quality_gate: Dict[str, Any],
) -> None:
    """Send alert when quality gate failed. Webhook (Slack P2) and/or email. Fire-and-forget."""
    if not quality_gate.get("passed", True):
        reasons = quality_gate.get("reasons") or quality_gate.get("failure_reasons") or []
        if not reasons:
            reasons = ["Quality gate failed (no reasons)."]
    else:
        return

    # Webhook (Slack incoming webhook or generic POST)
    if _WEBHOOK_URL:
        try:
            payload = _slack_message(
                run_id or "—",
                workspace_id or "default",
                report_id,
                report_url,
                reasons,
            )
            body = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                _WEBHOOK_URL,
                data=body,
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=10) as r:
                if r.status >= 400:
                    logger.warning("alert webhook status=%s", r.status)
        except urllib.error.URLError as e:
            logger.warning("alert webhook error err=%s", e)
        except Exception as e:
            logger.warning("alert webhook error err=%s", e)

    # Email: optional (e.g. send via SMTP or external API). For now we only log; can add SMTP later.
    if _ALERT_EMAIL:
        logger.info(
            "alert email (not sent; configure SMTP for delivery) to=%s run_id=%s reasons=%s",
            _ALERT_EMAIL,
            run_id,
            reasons,
        )

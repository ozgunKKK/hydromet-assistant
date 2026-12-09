"""Shared UI components: data status badges."""
from __future__ import annotations

STATUS_BADGES = {
    "VERIFIED": ("VERIFIED", "green"),
    "SOURCED": ("SOURCED", "blue"),
    "DB_INHERITED": ("DATABASE", "violet"),
    "ESTIMATED": ("ESTIMATE", "orange"),
    "UNVERIFIED": ("UNVERIFIED", "red"),
}


def badge_markdown(status: str) -> str:
    label, color = STATUS_BADGES[status]
    return f":{color}-badge[{label}]"

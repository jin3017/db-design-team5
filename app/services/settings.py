"""Shared accessors for validated operational settings."""

from app.repositories.sql import fetch_one


def expiry_alert_days() -> int:
    setting = fetch_one(
        "SELECT setting_value FROM SYSTEM_SETTING WHERE setting_key='EXPIRY_ALERT_DAYS'"
    )
    try:
        return max(1, min(365, int(setting["setting_value"]))) if setting else 7
    except (TypeError, ValueError):
        return 7

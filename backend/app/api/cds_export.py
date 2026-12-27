"""Append the same comparison audit to both CSV exports without shifting old columns."""
import json

_FIELDS = ("version", "end_date", "baseline_date", "actual_days", "status", "reason", "legacy")


def comparison_columns(periods):
    return [f"change_{period}_{key}" for period in periods for key in _FIELDS]


def comparison_values(changes, periods):
    for period in periods:
        change = changes.get(period)
        values = change.model_dump() if change else {}
        for key in _FIELDS:
            value = values.get(key)
            if key == "legacy":
                value = json.dumps(value, separators=(",", ":")) if value else None
            yield value

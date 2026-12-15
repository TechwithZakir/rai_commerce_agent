"""Courier adapter interface, read-only (CLAUDE.md rule 12): track, parse_webhook, normalise. No quote, book or cancel."""

from __future__ import annotations

from dataclasses import dataclass, field

STATUSES = (
    "booked",
    "picked_up",
    "in_transit",
    "out_for_delivery",
    "delivered",
    "failed_attempt",
    "returned",
    "cancelled",
)
TERMINAL = ("delivered", "returned", "cancelled")
# A status only moves forward along this order (a late, older event never moves it back).
ORDER = {
    s: i
    for i, s in enumerate(
        ("booked", "picked_up", "in_transit", "out_for_delivery", "failed_attempt", "delivered", "returned")
    )
}
ORDER["cancelled"] = 99


@dataclass(frozen=True)
class CourierEvent:
    reference: str  # the courier's tracking id
    raw_status: str | None
    status: str | None  # one of STATUSES, or None when the courier's word is not mapped
    text: str | None = None
    at: str | None = None  # ISO text as the courier gave it


@dataclass
class TrackResult:
    raw_status: str | None
    status: str | None
    events: list[CourierEvent] = field(default_factory=list)


class CourierAdapter:
    name = ""

    def track(self, reference: str, kind: str = "tracking") -> TrackResult:
        raise NotImplementedError

    def parse_webhook(self, headers, body) -> list[CourierEvent]:
        raise NotImplementedError

    def normalise(self, raw_status: str | None) -> str | None:
        raise NotImplementedError

    def test_connection(self) -> None:
        raise NotImplementedError


def moves_forward(current: str | None, new: str | None) -> bool:
    if not new:
        return False
    if not current:
        return True
    return ORDER.get(new, -1) > ORDER.get(current, -1)

"""Tests for the offline random keepalive message generator."""

from __future__ import annotations

import random
from datetime import UTC, datetime

from custom_components.gmx_keepalive.message_generator import (
    generate_keepalive_message,
)


def test_deterministic_seeded_generation() -> None:
    fixed = datetime(2026, 12, 25, 14, 30, tzinfo=UTC)
    s1, b1 = generate_keepalive_message(
        subject_prefix="Ping", now=fixed, rng=random.Random(42)
    )
    s2, b2 = generate_keepalive_message(
        subject_prefix="Ping", now=fixed, rng=random.Random(42)
    )
    assert s1 == s2
    assert b1 == b2
    assert s1.startswith("Ping 2026-12-25 [")
    assert "2026-12-25" in b1
    assert len(b1) < 120


def test_custom_template_and_unknown_placeholder_safety() -> None:
    fixed = datetime(2026, 12, 25, 9, 5, tzinfo=UTC)
    subject, body = generate_keepalive_message(
        subject_prefix="",
        custom_body_template="Check {date} {time} #{token} {unknown}",
        now=fixed,
        rng=random.Random(7),
    )
    assert subject.startswith("GMX Keepalive 2026-12-25 [")
    assert "Check 2026-12-25 09:05 #" in body
    assert "{unknown}" in body


def test_default_generation_utf8_and_variation() -> None:
    samples = {generate_keepalive_message() for _ in range(10)}
    assert len(samples) >= 8
    for subject, body in samples:
        assert subject.encode("utf-8")
        assert body.encode("utf-8")

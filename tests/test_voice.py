"""Voice-only rules (aac/voice.py VoiceGuard). Runs without Pipecat installed."""

import copy

import pytest

from aac import config
from aac.car import Car
from aac.engine import DemoEngine
from aac.sim import SimBox
from aac.voice import TOOLS, VoiceGuard


@pytest.fixture
def guard(tmp_path):
    cfg = copy.deepcopy(config.DEFAULTS)
    cfg["audit_log"] = str(tmp_path / "audit.jsonl")
    box = SimBox(clock=lambda: 0)
    car = Car(cfg, box=box, engine=DemoEngine(box), sleep=lambda s: box.advance(int(s * 1000)))
    return VoiceGuard(car), car


def engine_on(car):
    return car.car_status()["engine_running"]


def test_ai_cannot_confirm_on_its_own(guard):
    g, car = guard
    g.heard("start the car")
    r = g.call("start_engine", {"confirm": True})   # the AI skips the question
    assert r["needs_confirmation"] and not engine_on(car)


def test_spoken_yes_after_the_question_starts_it(guard):
    g, car = guard
    g.heard("start the car")
    assert g.call("start_engine", {"confirm": False})["needs_confirmation"]
    g.heard("Yes, go ahead.")
    assert g.call("start_engine", {"confirm": True})["ok"] and engine_on(car)


def test_anything_but_yes_cancels(guard):
    g, car = guard
    g.heard("start the car")
    g.call("start_engine", {"confirm": False})
    g.heard("actually no, wait")
    assert g.call("start_engine", {"confirm": True})["needs_confirmation"] and not engine_on(car)
    g.heard("what's the battery at")
    g.heard("yes")  # a yes after an unrelated turn doesn't revive the old request
    assert g.call("start_engine", {"confirm": True})["needs_confirmation"]


def test_yes_is_for_that_tool_only(guard):
    g, _ = guard
    g.heard("stop the engine")
    g.call("stop_engine", {"confirm": False})
    g.heard("yes")
    assert g.call("start_engine", {"confirm": True})["needs_confirmation"]


@pytest.mark.parametrize("text,yes", [("yes", True), ("Yeah do it", True), ("ok", True), ("yes, stop it", True),
                                      ("no", False), ("yes... no don't", False), ("maybe", False), ("not yes", False)])
def test_is_yes(text, yes):
    assert VoiceGuard.is_yes(text) is yes


def test_emergency_stop_by_voice(guard):
    g, car = guard
    g.heard("start the car"); g.call("start_engine", {}); g.heard("yes"); g.call("start_engine", {"confirm": True})
    assert engine_on(car)
    assert g.heard("EMERGENCY STOP!")["ok"]
    assert not any(car.box.relays.values())  # every relay released, ignition included


def test_every_voice_tool_exists_on_car(guard):
    _, car = guard
    for name, method, *_ in TOOLS:
        assert callable(getattr(car, method)), name


def test_plain_tools(guard):
    g, _ = guard
    assert g.call("lock_doors", {})["ok"]
    assert g.call("move_windows", {"direction": "up"})["ok"]
    assert not g.call("open_trunk", {})["ok"]

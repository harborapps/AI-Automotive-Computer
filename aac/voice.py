"""Talk to the car: a hands-free voice agent built on Pipecat (https://github.com/pipecat-ai/pipecat).

    pip install -r requirements-voice.txt
    python -m aac.voice --sim                    # try it on the simulator first
    python -m aac.voice                          # the real car, from aac.yaml

It listens on the computer's microphone, transcribes on the device with Whisper,
asks an AI what to do, and answers through the speaker with Piper (also on the device).
The AI is Claude by default (ANTHROPIC_API_KEY), or a local model through Ollama
(--llm ollama) when the car has no internet.

The voice agent calls the same Car methods as the MCP server, so the firmware limits
and aac.yaml policy apply unchanged. On top of that, voice adds two rules in code:

- Saying "emergency stop" (or "stop everything") releases every relay at once,
  without waiting for the AI.
- An action that needs confirmation (start or stop the engine) only goes through
  after the car asked for it and the very next thing you said was a clear yes.
  The AI cannot confirm on your behalf.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re

from . import config as config_mod
from .car import Car

SYSTEM = """\
You are the voice of a real car, talking with its driver through a microphone and speaker.
Everything you say is spoken aloud: answer in one or two short sentences, no lists, no symbols.

- Call car_status when you need to know what state the car is in.
- Say what you are about to do, then do it. Locking, windows, lights and the horn need no confirmation.
- start_engine and stop_engine move something real. Call them with confirm=false first; the car
  will ask for confirmation. Ask the driver plainly ("Start the engine? Say yes to confirm.").
  Only after they say yes, call again with confirm=true. Never assume a yes.
- Don't remote-start if the car might be in a closed garage; ask if you're unsure.
- Report what the engine data shows. Don't guess at a diagnosis.
- If anything sounds wrong, call emergency_stop.
"""

AFFIRMATIVE = re.compile(r"^\W*(yes|yeah|yep|yup|confirm(ed)?|do it|go ahead|sure|affirmative|ok(ay)?)\b", re.I)
NEGATION = re.compile(r"\b(no|not|don'?t|cancel|wait)\b", re.I)
EMERGENCY = re.compile(r"\b(emergency stop|stop everything|e[- ]?stop)\b", re.I)

# (tool name, Car method, description, JSON-schema properties, required)
TOOLS = [
    ("car_status", "car_status", "Battery, engine running or not, remote run timer, every control's state.", {}, []),
    ("read_engine_data", "read_engine_data", "Live engine data: rpm, speed, coolant, battery and more.",
     {"names": {"type": "array", "items": {"type": "string"}, "description": "Only these values (optional)."}}, []),
    ("read_fault_codes", "read_fault_codes", "Stored trouble codes with descriptions.", {}, []),
    ("lock_doors", "lock_doors", "Lock the doors.", {}, []),
    ("unlock_doors", "unlock_doors", "Unlock the doors.", {}, []),
    ("move_windows", "move_windows", "Move the windows up or down.",
     {"direction": {"type": "string", "enum": ["up", "down"]},
      "seconds": {"type": "number", "description": "How long to hold the switch (optional)."}}, ["direction"]),
    ("headlights", "headlights", "Turn the headlights on or off.", {"on": {"type": "boolean"}}, ["on"]),
    ("honk", "honk", "Sound the horn briefly.", {"seconds": {"type": "number"}}, []),
    ("start_engine", "start_engine", "Remote-start the engine. Needs the driver's spoken yes.",
     {"confirm": {"type": "boolean"}}, []),
    ("stop_engine", "stop_engine", "Stop the engine. Needs the driver's spoken yes.",
     {"confirm": {"type": "boolean"}}, []),
    ("extend_run_time", "extend_run_time", "Reset the remote-run timer so a remote-started engine keeps running.", {}, []),
    ("emergency_stop", "emergency_stop", "Release every relay immediately.", {}, []),
]


class VoiceGuard:
    """Voice-only rules around Car calls. No Pipecat needed, so it is unit-tested directly."""

    def __init__(self, car: Car):
        self.car = car
        self.last_heard = ""
        self.pending: set[str] = set()  # tools the car asked to confirm, waiting for a spoken yes

    def heard(self, text: str) -> dict | None:
        """Call with every final transcript. Returns the emergency-stop result if one was triggered."""
        self.last_heard = (text or "").strip()
        if EMERGENCY.search(self.last_heard):
            self.pending.clear()
            return self.car.emergency_stop()
        if not self.is_yes(self.last_heard):
            self.pending.clear()  # anything but a clear yes cancels a waiting confirmation
        return None

    @staticmethod
    def is_yes(text: str) -> bool:
        return bool(AFFIRMATIVE.search(text)) and not NEGATION.search(text)

    def call(self, name: str, args: dict) -> dict:
        method = {t[0]: t[1] for t in TOOLS}.get(name)
        if not method:
            return {"ok": False, "error": f"unknown tool {name}"}
        args = dict(args or {})
        if "confirm" in args:
            wants = bool(args["confirm"])
            allowed = wants and name in self.pending and self.is_yes(self.last_heard)
            args["confirm"] = allowed
            if wants and not allowed:
                self.pending.add(name)
                return {"ok": False, "needs_confirmation": True,
                        "error": "The driver hasn't said yes to this yet. Ask them, and wait for a clear yes."}
        result = getattr(self.car, method)(**args)
        if result.get("needs_confirmation"):
            self.pending.add(name)
        elif args.get("confirm"):
            self.pending.discard(name)
        return result


def _build_llm(kind: str, model: str | None):
    if kind == "ollama":
        from pipecat.services.ollama.llm import OLLamaLLMService
        return OLLamaLLMService(settings=OLLamaLLMService.Settings(
            model=model or "qwen2.5:3b", system_instruction=SYSTEM))
    from pipecat.services.anthropic.llm import AnthropicLLMService
    settings = {"system_instruction": SYSTEM}
    if model:
        settings["model"] = model
    return AnthropicLLMService(api_key=os.environ["ANTHROPIC_API_KEY"],
                               settings=AnthropicLLMService.Settings(**settings))


async def run(car: Car, llm_kind: str = "anthropic", model: str | None = None,
              whisper_model: str = "base.en", voice: str = "en_US-ryan-high") -> None:
    from loguru import logger
    from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
    from pipecat.audio.vad.silero import SileroVADAnalyzer
    from pipecat.frames.frames import Frame, LLMRunFrame, TranscriptionFrame, TTSSpeakFrame
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.worker import PipelineWorker, ProcessorUnusablePolicy
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.aggregators.llm_response_universal import (
        LLMContextAggregatorPair, LLMUserAggregatorParams)
    from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
    from pipecat.services.llm_service import FunctionCallParams
    from pipecat.services.piper.tts import PiperTTSService
    from pipecat.services.whisper.stt import WhisperSTTService
    from pipecat.transports.local.audio import LocalAudioTransport, LocalAudioTransportParams
    from pipecat.workers.runner import WorkerRunner

    guard = VoiceGuard(car)
    tts = PiperTTSService(settings=PiperTTSService.Settings(voice=voice))

    class Ears(FrameProcessor):
        """Sees every final transcript before the AI does: emergency stop and the yes-check."""

        async def process_frame(self, frame: Frame, direction: FrameDirection):
            await super().process_frame(frame, direction)
            if isinstance(frame, TranscriptionFrame):
                logger.info(f"heard: {frame.text!r}")
                stopped = await asyncio.to_thread(guard.heard, frame.text)
                if stopped is not None:
                    await tts.queue_frame(TTSSpeakFrame("Emergency stop. All relays released."))
                    return  # handled; the AI doesn't need this one
            await self.push_frame(frame, direction)

    def schema(name, _method, desc, props, required):
        async def handler(params: FunctionCallParams):
            result = await asyncio.to_thread(guard.call, name, dict(params.arguments or {}))
            await params.result_callback(result)
        return FunctionSchema(name=name, description=desc, properties=props, required=required, handler=handler)

    transport = LocalAudioTransport(LocalAudioTransportParams(audio_in_enabled=True, audio_out_enabled=True))
    stt = WhisperSTTService(device="cpu", compute_type="int8",
                            settings=WhisperSTTService.Settings(model=whisper_model))
    llm = _build_llm(llm_kind, model)

    context = LLMContext(tools=[schema(*t) for t in TOOLS])
    user_agg, assistant_agg = LLMContextAggregatorPair(
        context, user_params=LLMUserAggregatorParams(vad_analyzer=SileroVADAnalyzer()))
    pipeline = Pipeline([transport.input(), stt, Ears(), user_agg, llm, tts, transport.output(), assistant_agg])
    worker = PipelineWorker(pipeline, processor_unusable_policy=ProcessorUnusablePolicy.END)
    runner = WorkerRunner()
    await runner.add_workers(worker)
    context.add_message({"role": "developer", "content": f"Greet the driver of {car.cfg.get('car_name', 'the car')} in one short sentence."})
    await worker.queue_frames([LLMRunFrame()])
    await runner.run()


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Talk to the car (Pipecat voice agent)")
    ap.add_argument("--config", help="path to aac.yaml (default ./aac.yaml, or $AAC_CONFIG)")
    ap.add_argument("--sim", action="store_true", help="use the simulator, whatever aac.yaml says")
    ap.add_argument("--llm", choices=["anthropic", "ollama"], default="anthropic")
    ap.add_argument("--model", help="LLM model name (default: the service's default / qwen2.5:3b for Ollama)")
    ap.add_argument("--whisper", default="base.en", help="Whisper model: tiny.en (Pi 4), base.en, small.en (Jetson)")
    ap.add_argument("--voice", default="en_US-ryan-high", help="Piper voice")
    a = ap.parse_args(argv)
    cfg = config_mod.load(a.config)
    if a.sim:
        cfg["box"]["url"] = "sim"
        cfg["can"]["backend"] = "sim"
        if cfg["engine"]["adapter"] != "none":
            cfg["engine"]["adapter"] = "demo"
    asyncio.run(run(Car(cfg), a.llm, a.model, a.whisper, a.voice))


if __name__ == "__main__":
    main()

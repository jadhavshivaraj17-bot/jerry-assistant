#!/usr/bin/env python3
"""Pass/fail report for Jerry's voice commands. No device and no paid voice."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from app.services.assistant_local import (  # noqa: E402
    VoiceQuota,
    clone_voice,
    plan_agent,
    plan_display,
    plan_open,
    plan_trip,
    preview_voice,
    private_notice,
    resolve_tts,
    route_speech,
    search_files,
    suggest_inbox,
    voice_plan,
)


def check(name: str, ok: bool, detail: str, rows: list[tuple[str, str, str]]) -> None:
    rows.append((name, "PASS" if ok else "FAIL", detail))


def main() -> int:
    rows: list[tuple[str, str, str]] = []
    plan = voice_plan({})
    check("voice default", plan["tts"] == "kokoro" and plan["voice"] == "am_michael" and plan["paid"] is False, plan["voice"], rows)
    check("edge off", plan["edge_enabled"] is False, str(plan["edge_enabled"]), rows)
    check("piper not linked", plan["piper_linked"] is False and "piper" not in plan["tts_chain"], ",".join(plan["tts_chain"]), rows)
    check("paid voice refused", resolve_tts("elevenlabs", "rachel")["engine"] == "system", "system", rows)
    check("edge stays off", resolve_tts("edge", "en-US-GuyNeural")["engine"] == "kokoro", "kokoro", rows)
    guy = resolve_tts("edge", "en-US-GuyNeural", ready={"kokoro", "edge", "system"})
    check("edge when enabled", guy["voice"] == "en-US-GuyNeural", guy["voice"], rows)
    preview = preview_voice("kokoro", "bm_george", "Hello there. How are you?")
    check("preview sentences", preview["sentences"] == ["Hello there.", "How are you?"], str(preview["sentences"]), rows)
    check("clone needs consent", clone_voice(consent=False, source="own")["allowed"] is False, "blocked", rows)
    check("no celebrity clone", clone_voice(consent=True, source="celebrity")["allowed"] is False, "blocked", rows)
    check("own voice clone", clone_voice(consent=True, source="own")["allowed"] is True, "allowed", rows)

    quota = VoiceQuota()
    unwired = route_speech(private=False, quota=VoiceQuota())
    check("unwired cascade does not claim live", unwired["stt"] == "faster_whisper", unwired["stt"], rows)
    live = route_speech(private=False, quota=quota, live_ready=True)
    check("gemini live while quota remains", live["stt"] == "gemini_live" and quota.gemini_live == 19, live["stt"], rows)
    check("quota is shown", "left" in live["notice"], live["notice"], rows)
    private = route_speech(private=True, quota=VoiceQuota())
    check("private mode skips gemini", private["stt"] == "faster_whisper" and private["text_model"] == "openrouter_free_nolog", private["stt"], rows)
    check("email private by default", "Private mode is on" in private_notice("email"), private_notice("email"), rows)

    display = plan_display("connect the laptop to the TV")
    check("extend display", display["command"] == "DisplaySwitch.exe /extend", display["command"], rows)
    check("duplicate", "/clone" in plan_display("duplicate the screen")["command"], "clone", rows)
    check("second screen", "/external" in plan_display("second screen only")["command"], "external", rows)
    check("disconnect", "/internal" in plan_display("disconnect")["command"], "internal", rows)
    cast = plan_display("cast to the TV")
    check("wireless waits", "Win+K" in cast["command"] and cast["needs_confirmation"], cast["command"], rows)

    paths = [r"D:\work\PSPC tracker.xlsx", r"D:\work\PSPC tracker copy.xlsx", r"D:\payroll\wages.xlsx"]
    hits = search_files("pspc tracker", paths, ["payroll"])
    check("file tie offers at most three", 1 <= len(hits) <= 3 and all("payroll" not in hit["path"] for hit in hits), str(len(hits)), rows)
    opened = plan_open(r"D:\work\PSPC tracker.xlsx")
    check("excel maximize", "excel" in opened["command"] and opened["keys"] == "ctrl+shift+f1", opened["keys"], rows)
    deck = plan_open(r"D:\work\Friday deck.pptx")
    check("slideshow", deck["command"].startswith("powerpnt.exe /s"), deck["command"], rows)
    pdf = plan_open(r"D:\work\brief.pdf")
    check("pdf full screen key", pdf["keys"] == "f11", pdf["keys"], rows)
    check("payroll refused", plan_open(r"D:\payroll\wages.xlsx", ["payroll"])["refused"] is True, "refused", rows)
    from app.services.assistant_local import trip_place

    check("trip place stops at the city", trip_place("plan a trip to Muscat next Friday and book flights") == "Muscat", trip_place("plan a trip to Muscat next Friday and book flights"), rows)
    check("tomorrow is not part of the city", trip_place("Abu Dhabi tomorrow") == "Abu Dhabi", trip_place("Abu Dhabi tomorrow"), rows)
    check("hotel in a city", trip_place("hotel in Dubai") == "Dubai", trip_place("hotel in Dubai"), rows)
    check("payroll filename is hidden", search_files("payroll", [r"D:\work\Payroll_2026.xlsx"]) == [], "hidden", rows)
    check("payment command refused", plan_agent("transfer 500 AED")["refused"] and plan_agent("pay the invoice")["refused"], "refused", rows)
    hidden = search_files("wages", [r"D:\work\wages.xlsx", r"D:\work\notes.txt"])
    check("search hides payroll files", all("wages" not in hit["name"].lower() for hit in hidden), str(hidden), rows)

    mail = suggest_inbox([{"subject": "Deck review?", "body": "Can you reply?"}])
    check("mail never sends", mail["sends"] is False and "Mail.Send" not in str(mail), "draft only", rows)
    trip = plan_trip("book a flight to Lisbon", datetime(2026, 12, 16, 8))
    check("booking stops at payment", trip["stops_at_payment"] and not trip["enters_card"], trip["speech"], rows)
    check("card refused", plan_trip("pay with my credit card")["refused"] is True, "refused", rows)
    agent = plan_agent("pull the PSPC tracker and next slide", [r"D:\work\PSPC tracker.xlsx"])
    check("agent holds the file", agent["pending"] and agent["pending"][0]["tool"] == "files", agent["speech"], rows)
    check("stop", plan_agent("Jerry stop")["stopped"] is True, "stopped", rows)
    check("bank refused", plan_agent("what is my bank balance")["refused"] is True, "refused", rows)
    check("invoice payment hidden", search_files("invoice", [r"D:\work\Invoice-Payment.pdf"]) == [], "hidden", rows)
    from app.services.speech_runtime import NotesRecorder, live_reply

    unwired_live = live_reply({"pcm": "AAA="}, session=None)
    check("live socket without a session", unwired_live["stt"] == "faster_whisper" and unwired_live["provider"] != "gemini_live", unwired_live["provider"], rows)
    saved_notes: list = []
    recorder = NotesRecorder(
        capture=lambda seconds=0.5, mic=True: {"ok": True, "pcm": b"pcm", "method": "wasapi_loopback"},
        transcribe=lambda pcm: "We decided to keep the notes.",
        save=saved_notes.append,
    )
    started = recorder.start()
    finished = recorder.stop()
    check("notes capture saves a summary", started["running"] and finished["saved"] and saved_notes and "decided" in finished["summary"], finished["summary"], rows)

    failed = [row for row in rows if row[1] == "FAIL"]
    print("Jerry voice-command report")
    print(f"{'category':<32} {'result':<6} detail")
    for name, result, detail in rows:
        print(f"{name:<32} {result:<6} {detail}")
    print(f"{len(rows) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Measure the selected WASAPI output through the unmodified Copilot interface."""
import argparse
from collections import deque
from datetime import datetime
import json
from pathlib import Path
import statistics
import subprocess
import time
import wave

import numpy as np
from playwright.sync_api import TimeoutError, expect, sync_playwright
import pyaudiowpatch as pa
from rapidfuzz.distance import Levenshtein
import soxr

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:18765/"
DEVICE = "ATR2500x-USB Microphone"

OBSERVE = """
window.measurements = {events: [], subtitle: [], reply: []};
const now = () => performance.timeOrigin + performance.now();
const WebSocketImpl = window.WebSocket;
window.WebSocket = class extends WebSocketImpl {
  constructor(...args) {
    super(...args);
    this.addEventListener("message", ({data}) => {
      const event = JSON.parse(data);
      if (event.type !== "levels") {
        window.measurements.events.push({at: now(), ...event});
      }
    });
  }
};

const seen = new WeakSet();
function noteRendered(selector, kind) {
  for (const node of document.querySelectorAll(selector)) {
    if (seen.has(node)) continue;
    seen.add(node);
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (!node.isConnected || !node.getClientRects().length) return;
      window.measurements[kind].push({
        at: now(),
        id: node.id,
        text: node.innerText.trim(),
        trigger: node.querySelector(".meta b")?.textContent,
      });
    }));
  }
}
function observe() {
  new MutationObserver(() => {
    noteRendered("#transcript .Participant .seg", "subtitle");
    noteRendered("#cards .card:not(.answer)", "reply");
  }).observe(document.body, {childList: true, subtree: true});
}
document.addEventListener("DOMContentLoaded", observe, {once: true});
"""


def devices(audio, name):
    wasapi = audio.get_host_api_info_by_type(pa.paWASAPI)
    outputs = [
        audio.get_device_info_by_index(i)
        for i in range(audio.get_device_count())
    ]
    outputs = [
        device for device in outputs
        if device["hostApi"] == wasapi["index"] and device["maxOutputChannels"] > 0
    ]
    output = next((device for device in outputs if name.casefold() in device["name"].casefold()), None)
    if not output:
        available = ", ".join(device["name"] for device in outputs)
        raise ValueError(f"Output {name!r} is unavailable. Devices: {available}")
    loopback = audio.get_wasapi_loopback_analogue_by_dict(output)
    return output, loopback


def speech_range(samples, rate):
    width = rate // 100
    blocks = np.pad(samples, (0, (-len(samples)) % width)).reshape(-1, width)
    rms = np.sqrt(np.mean(blocks**2, axis=1))
    loud = np.flatnonzero(rms >= max(0.001, rms.max() * 0.02))
    return int(loud[0] * width), min(len(samples), int((loud[-1] + 1) * width))


def align_recording(reference, captured, rate):
    stride = max(1, rate // 6000)
    ref = reference[::stride]
    rec = captured[::stride]
    if len(rec) < len(ref):
        raise RuntimeError("The loopback recording is shorter than the reference.")
    fft_size = 1 << (len(rec) + len(ref) - 2).bit_length()
    matches = np.fft.irfft(np.fft.rfft(rec, fft_size) * np.fft.rfft(ref, fft_size).conj())
    lag = int(np.argmax(np.abs(matches[: len(rec) - len(ref) + 1])))
    aligned = rec[lag : lag + len(ref)]
    correlation = float(np.corrcoef(ref, aligned)[0, 1])
    return lag * stride, correlation


def speech_positions(reference, captured, rate):
    start, end = speech_range(reference, rate)
    offset, correlation = align_recording(reference, captured, rate)
    if correlation >= 0.70:
        return offset + start, offset + end, correlation

    # Identify each end separately when the virtual endpoint drifts.
    width = min(rate, (end - start) // 2)
    start_lag, start_match = align_recording(reference[start : start + width], captured[: start + 2 * rate], rate)
    base = max(0, end - width - rate)
    end_lag, end_match = align_recording(reference[end - width : end], captured[base:], rate)
    if min(start_match, end_match) < 0.45:
        raise RuntimeError(f"Could not align loopback speech endpoints ({start_match:.3f}, {end_match:.3f}).")
    return start_lag, base + end_lag + width, min(start_match, end_match)


def play_and_measure(audio, output, loopback, path, capture_path):
    with wave.open(str(path)) as source:
        assert source.getsampwidth() == 2 and source.getnchannels() == 1
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
        source_rate = source.getframerate()
    out_rate = int(output["defaultSampleRate"])
    in_rate = int(loopback["defaultSampleRate"])
    out_channels = min(2, int(output["maxOutputChannels"]))
    in_channels = int(loopback["maxInputChannels"])
    mono = samples.astype(np.float32) / 32768
    pcm = soxr.resample(mono, source_rate, out_rate)
    pcm = np.pad(pcm, (out_rate // 4, out_rate // 2))
    pcm = (np.repeat(pcm[:, None], out_channels, axis=1) * 32767).astype("<i2")
    blocks = deque()

    def record(data, frames, timing, status):
        blocks.append((time.time_ns() / 1e6, data, frames, timing, status))
        return None, pa.paContinue

    sink = audio.open(
        format=pa.paInt16, channels=out_channels, rate=out_rate,
        output=True, output_device_index=int(output["index"]), start=False,
    )
    capture = audio.open(
        format=pa.paInt16, channels=in_channels, rate=in_rate, input=True,
        input_device_index=int(loopback["index"]), frames_per_buffer=in_rate // 100,
        stream_callback=record,
    )
    try:
        sink.start_stream()
        sink.write(pcm.tobytes())
        time.sleep(0.20)
    finally:
        sink.close()
        capture.stop_stream()
        capture.close()

    raw = b"".join(block[1] for block in blocks)
    with wave.open(str(capture_path), "wb") as out:
        out.setparams((in_channels, 2, in_rate, 0, "NONE", "not compressed"))
        out.writeframes(raw)
    captured = np.frombuffer(raw, dtype="<i2").reshape(-1, in_channels).mean(axis=1) / 32768
    reference = soxr.resample(mono, source_rate, in_rate)
    start, end, correlation = speech_positions(reference, captured, in_rate)

    def stamp(frame):
        remaining = frame
        for callback_ms, data, frames, timing, status in blocks:
            if remaining < frames:
                adc_age = timing["current_time"] - timing["input_buffer_adc_time"]
                callback_estimate = callback_ms - (frames - remaining) * 1000 / in_rate
                return {
                    "ms": callback_estimate,
                    "callback_buffer_ms": frames * 1000 / in_rate,
                    "portaudio_adc_age_ms": adc_age * 1000,
                    "status": status,
                }
            remaining -= frames
        raise RuntimeError("Speech endpoint fell outside the loopback capture.")

    return {
        "start": stamp(start),
        "end": stamp(end),
        "correlation": correlation,
        "loopback_rate": in_rate,
        "playback_rate": out_rate,
    }


def normalize(text):
    try:
        from opencc import OpenCC
    except ImportError:
        converted = text
    else:
        converted = OpenCC("t2s").convert(text)
    return "".join(char.casefold() for char in converted if char.isalnum())


def run(question, page, audio, output, loopback, result_dir, audio_dir):
    question_id = question["id"]
    if page.locator("#mic.muted").count() == 0:
        page.locator("#mic").click()
        expect(page.locator("#mic.muted")).to_be_visible()
    page.evaluate("for (const list of Object.values(window.measurements)) list.length = 0")
    page.locator("#meeting").click()
    expect(page.locator("#meeting.live")).to_be_visible(timeout=8000)
    page.wait_for_timeout(300)
    clock = play_and_measure(
        audio, output, loopback, audio_dir / f"{question_id}.wav",
        result_dir / f"{question_id}-loopback.wav",
    )
    start, end = (clock[key]["ms"] for key in ("start", "end"))
    try:
        page.wait_for_function(
            "end => window.measurements.reply.some(reply => reply.at >= end)",
            arg=end, timeout=20000,
        )
    except TimeoutError:
        pass
    page.wait_for_timeout(350)
    observed = page.evaluate("window.measurements")
    subtitles = [entry for entry in observed["subtitle"] if entry["at"] >= start]
    replies = [entry for entry in observed["reply"] if entry["at"] >= end]
    before_end = [entry for entry in observed["reply"] if start <= entry["at"] < end]
    response = replies[0] if replies else None
    paired_event = next((
        event for event in observed["events"]
        if event["type"] == "suggestion" and response
        and event["trigger"] == response["trigger"] and event["at"] <= response["at"]
    ), None)
    transcript = "".join(entry["text"] for entry in subtitles)
    reference = normalize(question["text"])
    latency = {
        "speech_start_to_first_subtitle_ms": subtitles[0]["at"] - start if subtitles else None,
        "speech_end_to_last_subtitle_ms": subtitles[-1]["at"] - end if subtitles else None,
        "speech_end_to_reply_ms": response["at"] - end if response else None,
        "model_request_ms": paired_event["ms"] if paired_event else None,
        "suggestion_received_to_painted_ms": response["at"] - paired_event["at"] if paired_event else None,
    }
    result = {
        "id": question_id,
        "reference": question["text"],
        "transcript": transcript,
        "raw_error_rate": Levenshtein.distance(reference, normalize(transcript)) / len(reference),
        "reply": response,
        "early_replies": before_end,
        "latency": latency,
        "clock": clock,
        "observed": observed,
    }
    page.screenshot(path=str(result_dir / f"{question_id}-screen.png"), full_page=True)
    page.locator("#meeting").click()
    expect(page.locator("#meeting.live")).to_have_count(0)
    (result_dir / f"{question_id}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(question_id, json.dumps(latency), flush=True)
    print("Transcript:", transcript, flush=True)
    print("Reply:", response["text"] if response else "(none)", flush=True)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--list-devices", action="store_true")
    parser.add_argument("--device", default=DEVICE, help="Substring of the Windows playback device selected in the app.")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--language", choices=("en", "zh"), default="en")
    args = parser.parse_args()
    audio = pa.PyAudio()
    try:
        selected = devices(audio, args.device)
        if args.list_devices:
            print(json.dumps(selected, ensure_ascii=False, indent=2))
            return
        audio_dir = ROOT / "test-audio" / "english" if args.language == "en" else ROOT / "test-audio"
        questions = json.loads((audio_dir / "questions.json").read_text(encoding="utf-8-sig"))
        run_dir = ROOT / "results" / datetime.now().strftime("%Y%m%d-%H%M%S")
        run_dir.mkdir()
        with sync_playwright() as browser:
            context = browser.chromium.launch_persistent_context(
                user_data_dir=str(ROOT / "work" / "benchmark-browser"),
                channel="msedge", headless=False, no_viewport=True,
                args=["--window-size=850,900", "--no-first-run", "--no-default-browser-check",
                      "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                      "--disable-features=Translate,msEdgeTranslate"],
            )
            try:
                page = context.pages[0]
                page.add_init_script(OBSERVE)
                page.goto(URL)
                page.bring_to_front()
                page.wait_for_function(
                    "window.measurements.events.some(e => e.type === 'stt' && e.ready)",
                    timeout=120000,
                )
                print("Browser ready, playback on:", selected[0]["name"], flush=True)
                results = [
                    run(q, page, audio, *selected, run_dir, audio_dir)
                    for q in questions[: args.limit]
                ]
                page.wait_for_function("window.measurements.events.some(e => e.type === 'saved')", timeout=30000)
            finally:
                if context.pages and context.pages[0].locator("#meeting.live").count():
                    context.pages[0].locator("#meeting.live").click()
                context.close()
        summary = {
            "commit": subprocess.check_output(
                ["git", "-C", str(ROOT / "upstream"), "rev-parse", "HEAD"], text=True
            ).strip(),
            "devices": selected,
            "results": [
                {key: value for key, value in result.items() if key not in ("observed", "clock")}
                for result in results
            ],
            "median_ms": {
                key: statistics.median(v)
                for key in results[0]["latency"]
                if (v := [r["latency"][key] for r in results if r["latency"][key] is not None])
            },
        }
        (run_dir / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print("Summary:", run_dir / "summary.json", flush=True)
    finally:
        audio.terminate()


if __name__ == "__main__":
    main()

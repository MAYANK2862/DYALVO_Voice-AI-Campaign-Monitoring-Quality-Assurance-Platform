"""Synthetic call transcript and telephony WAV audio generator for Call QA Inspection."""

import io
import math
import struct
import wave
from typing import Optional


def build_synthetic_transcript(
    call_status: str,
    failure_reason: Optional[str],
    conversion_status: bool,
    customer_name: str,
    campaign_id: str,
) -> list[dict[str, str]]:
    """Generate a realistic turn-by-turn Voice AI call transcript matching the call outcome."""
    first_name = (customer_name or "Customer").split()[0]

    if call_status == "Connected":
        turns = [
            {
                "speaker": "AI Agent",
                "time": "00:02",
                "text": f"Namaste {first_name} ji, I am calling from the Voice AI desk regarding campaign {campaign_id}. Is this a good time for a quick 1-minute update?",
            },
            {
                "speaker": "Customer",
                "time": "00:09",
                "text": "Haan, boliye. Kya details hain?",
            },
            {
                "speaker": "AI Agent",
                "time": "00:15",
                "text": "Aapke account par pre-verified offer active hai with zero paperwork and instant digital approval. Would you like me to share the eligibility summary?",
            },
        ]
        if conversion_status:
            turns.extend(
                [
                    {
                        "speaker": "Customer",
                        "time": "00:26",
                        "text": "Theek hai, mujhe WhatsApp par details bhej dijiye aur callback schedule kar dijiye.",
                    },
                    {
                        "speaker": "AI Agent",
                        "time": "00:34",
                        "text": "Done! Details have been sent and your confirmation is logged. Thank you for your time!",
                    },
                ]
            )
        else:
            turns.extend(
                [
                    {
                        "speaker": "Customer",
                        "time": "00:25",
                        "text": "Abhi mujhe zaroorat nahi hai, maybe next month.",
                    },
                    {
                        "speaker": "AI Agent",
                        "time": "00:31",
                        "text": "Understood, thank you for letting me know. Have a great day ahead!",
                    },
                ]
            )
        return turns

    # Failure-specific realistic diagnostic transcripts
    if failure_reason == "AI Agent Error":
        return [
            {
                "speaker": "AI Agent",
                "time": "00:02",
                "text": f"Namaste {first_name} ji, calling regarding {campaign_id}.",
            },
            {
                "speaker": "Customer",
                "time": "00:07",
                "text": "Rate of interest aur processing fee exact kitna lagega?",
            },
            {
                "speaker": "System",
                "time": "00:12",
                "text": "[AI Agent Error: ASR silence timeout / intent parser failed to map pricing query]",
            },
        ]
    if failure_reason == "Call Disconnected":
        return [
            {
                "speaker": "AI Agent",
                "time": "00:02",
                "text": f"Namaste {first_name} ji, calling about your inquiry on {campaign_id}.",
            },
            {
                "speaker": "Customer",
                "time": "00:06",
                "text": "Hello? Awaaz kat rahi hai...",
            },
            {
                "speaker": "System",
                "time": "00:09",
                "text": "[Call Disconnected: RTP media stream terminated unexpectedly]",
            },
        ]
    if failure_reason == "No Response":
        return [
            {
                "speaker": "AI Agent",
                "time": "00:03",
                "text": f"Hello {first_name} ji, am I audible?",
            },
            {
                "speaker": "System",
                "time": "00:11",
                "text": "[No Response: 8 seconds of post-connect silence detected; call auto-closed]",
            },
        ]
    if failure_reason == "Invalid Phone Number":
        return [
            {
                "speaker": "System",
                "time": "00:01",
                "text": "[Invalid Phone Number: SIP 404 Not Found / malformed subscriber number rejected by carrier]",
            }
        ]
    if failure_reason == "Customer Not Reachable":
        return [
            {
                "speaker": "System",
                "time": "00:02",
                "text": "[Carrier Status: Subscriber switched off or out of coverage area (SIP 480)]",
            }
        ]
    if failure_reason == "Network Failure":
        return [
            {
                "speaker": "System",
                "time": "00:03",
                "text": "[Network Failure: SIP trunk congestion / 503 Service Unavailable during outbound INVITE]",
            }
        ]
    return [
        {
            "speaker": "System",
            "time": "00:02",
            "text": f"[Call Failed: {failure_reason or 'Other'}]",
        }
    ]


def generate_synthetic_call_wav(
    call_id: str,
    call_status: str,
    duration_sec: int,
) -> bytes:
    """Synthesize a lightweight telephony-style WAV audio sample using Python stdlib.

    Connected calls produce a soft ringback followed by modulated voice-cadence tones;
    Failed calls produce a ring tone followed by an error/disconnect triple-beep.
    """
    sample_rate = 8000
    clip_seconds = 4.0 if call_status == "Connected" else 2.5
    num_samples = int(sample_rate * clip_seconds)

    # Deterministic slight pitch variation per call_id
    pitch_offset = (sum(ord(ch) for ch in (call_id or "CALL")) % 40) - 20

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        frames = bytearray()
        for i in range(num_samples):
            t = i / sample_rate
            amp = 0.0
            if call_status == "Connected":
                # 0.0 - 0.8s ringback (440 + 480 Hz)
                if t < 0.8:
                    amp = 0.18 * (math.sin(2 * math.pi * 440 * t) + math.sin(2 * math.pi * 480 * t)) * 0.5
                # 1.0 - 2.3s AI speech cadence
                elif 1.0 <= t < 2.3:
                    env = 0.5 + 0.5 * math.sin(2 * math.pi * 4.5 * t)
                    f1 = 210 + pitch_offset + 25 * math.sin(2 * math.pi * 2.2 * t)
                    amp = 0.22 * env * math.sin(2 * math.pi * f1 * t)
                # 2.5 - 3.7s customer response cadence
                elif 2.5 <= t < 3.7:
                    env = 0.5 + 0.5 * math.sin(2 * math.pi * 5.0 * t)
                    f2 = 165 + pitch_offset + 20 * math.sin(2 * math.pi * 3.0 * t)
                    amp = 0.20 * env * math.sin(2 * math.pi * f2 * t)
            else:
                # 0.0 - 0.8s ringback, then triple error tone (620 Hz)
                if t < 0.8:
                    amp = 0.18 * math.sin(2 * math.pi * 440 * t)
                elif (1.0 <= t < 1.25) or (1.4 <= t < 1.65) or (1.8 <= t < 2.05):
                    amp = 0.24 * math.sin(2 * math.pi * 620 * t)

            sample_int = max(-32767, min(32767, int(amp * 32767)))
            frames.extend(struct.pack("<h", sample_int))

        wf.writeframes(bytes(frames))

    return buf.getvalue()

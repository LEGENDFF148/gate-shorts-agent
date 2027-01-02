"""Free Edge-TTS voiceover generator with scene & word timings + lip-bounce envelope."""
from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
from pathlib import Path

import edge_tts
import numpy as np


def _get_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _audio_envelope(mp3_path: Path, fps: int = 30) -> tuple[float, list[float]]:
    """Decode MP3 to mono PCM via ffmpeg and return (duration_sec, normalized_rms_per_frame)."""
    ffmpeg = _get_ffmpeg()
    sample_rate = 16000
    cmd = [
        ffmpeg,
        "-y",
        "-i", str(mp3_path),
        "-ac", "1",
        "-ar", str(sample_rate),
        "-f", "s16le",
        "pipe:1",
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
    pcm = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    if pcm.size == 0:
        return 0.0, []

    duration = pcm.size / sample_rate
    hop = max(1, sample_rate // fps)
    rms = []
    for start in range(0, pcm.size, hop):
        chunk = pcm[start : start + hop]
        rms.append(float(np.sqrt(np.mean(chunk * chunk))))
    peak = max(rms) if rms else 1.0
    norm = [min(1.0, v / (peak + 1e-6)) for v in rms]
    return duration, norm


# Per-scene vocal delivery profiles (gives natural emotion, pacing & energy shifts!)
EMOTION_PROFILES: dict[str, tuple[str, str]] = {
    "hook": ("+10%", "+6Hz"),       # Punchy, scroll-stopping excitement
    "question": ("+1%", "+4Hz"),    # Slightly slower & curious so viewers think
    "concept": ("+3%", "+0Hz"),     # Clear, confident teaching tone
    "deep_dive": ("+2%", "-1Hz"),   # Calm, thorough step-by-step explanation
    "trap": ("+8%", "-4Hz"),        # Urgent, serious warning tone
    "trap_check": ("+8%", "-4Hz"),  # Urgent, serious warning tone
    "warning": ("+8%", "-4Hz"),     # Urgent, serious warning tone
    "answer": ("+5%", "+3Hz"),      # Crisp, satisfying reveal
    "cta": ("+7%", "+5Hz"),         # Warm, value-driven close
}


def _has_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097F" for ch in text)


_DEVA_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ळ": "l",
    "क़": "q", "ख़": "kh", "ग़": "gh", "ज़": "z", "ड़": "d", "ढ़": "dh", "फ़": "f",
}
_DEVA_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e",
}
_DEVA_MATRAS = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e",
    "ं": "n", "ँ": "n", "ः": "h", "्": "",
}
_DEVA_DIGITS = {"०": "0", "१": "1", "२": "2", "३": "3", "४": "4", "५": "5", "६": "6", "७": "7", "८": "8", "९": "9"}


def devanagari_to_roman(text: str) -> str:
    """Convert Devanagari words to clean Roman Hinglish for crisp Pillow captions (no libraqm needed)."""
    if not _has_devanagari(text):
        return text
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        # Handle common conjuncts: क्ष, त्र, ज्ञ, श्र
        if i + 2 < n and text[i + 1] == "्":
            pair = text[i] + text[i + 1] + text[i + 2]
            conj_map = {"क्ष": "ksh", "त्र": "tr", "ज्ञ": "gy", "श्र": "shr"}
            if pair in conj_map:
                cons = conj_map[pair]
                i += 3
                if i < n and text[i] in _DEVA_MATRAS:
                    out.append(cons + _DEVA_MATRAS[text[i]])
                    i += 1
                elif i < n and text[i] in _DEVA_CONSONANTS:
                    out.append(cons + "a")
                else:
                    out.append(cons)
                continue
        # Handle nukta combinations like ज़, फ़, ड़
        if i + 1 < n and text[i + 1] == "\u093C" and (ch + "\u093C") in _DEVA_CONSONANTS:
            cons = _DEVA_CONSONANTS[ch + "\u093C"]
            i += 2
            if i < n and text[i] in _DEVA_MATRAS:
                out.append(cons + _DEVA_MATRAS[text[i]])
                i += 1
            else:
                out.append(cons + ("a" if i < n and text[i] in _DEVA_CONSONANTS else ""))
            continue
        if ch in _DEVA_CONSONANTS:
            cons = _DEVA_CONSONANTS[ch]
            i += 1
            if i < n and text[i] in _DEVA_MATRAS:
                out.append(cons + _DEVA_MATRAS[text[i]])
                i += 1
            elif i < n and (text[i] in _DEVA_CONSONANTS or text[i] in _DEVA_VOWELS):
                out.append(cons + "a")
            else:
                out.append(cons)
        elif ch in _DEVA_VOWELS:
            out.append(_DEVA_VOWELS[ch])
            i += 1
        elif ch in _DEVA_MATRAS:
            out.append(_DEVA_MATRAS[ch])
            i += 1
        elif ch in _DEVA_DIGITS:
            out.append(_DEVA_DIGITS[ch])
            i += 1
        elif ch == "।":
            out.append(".")
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


async def _synth_segment(
    text: str,
    out_path: Path,
    voice: str,
    rate: str,
    pitch: str = "+0Hz",
) -> list[dict]:
    """Synthesize one scene's voiceover with emotion (rate/pitch) and Hindi-safe fallback voices."""
    if _has_devanagari(text):
        # Never use en-IN-* voices for Devanagari text — they silently skip Hindi words!
        candidates = ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"]
        if voice.startswith("hi-IN-") and voice not in candidates:
            candidates.insert(0, voice)
        elif voice.startswith("hi-IN-"):
            candidates.remove(voice)
            candidates.insert(0, voice)
    else:
        candidates = [voice]
        for fb in ("hi-IN-MadhurNeural", "en-IN-PrabhatNeural", "en-IN-NeerjaNeural"):
            if fb not in candidates:
                candidates.append(fb)

    last_err: Exception | None = None
    for v in candidates:
        for attempt in range(3):
            try:
                communicate = edge_tts.Communicate(text=text, voice=v, rate=rate, pitch=pitch)
                words: list[dict] = []
                got_audio = False
                with open(out_path, "wb") as audio_file:
                    async for chunk in communicate.stream():
                        if chunk["type"] == "audio":
                            audio_file.write(chunk["data"])
                            got_audio = True
                        elif chunk["type"] == "WordBoundary":
                            start_s = chunk["offset"] / 10_000_000.0
                            dur_s = chunk["duration"] / 10_000_000.0
                            words.append({
                                "word": chunk["text"],
                                "start": start_s,
                                "end": start_s + max(0.08, dur_s),
                            })
                if got_audio:
                    return words
                last_err = RuntimeError(f"Empty audio returned for voice {v}")
            except Exception as exc:
                last_err = exc
                print(f"[TTS] Retry {attempt + 1}/3 failed for {v}: {exc}")
                await asyncio.sleep(1.5 * (attempt + 1))

    raise RuntimeError(f"All TTS attempts failed: {last_err}")


def _concat_mp3(segments: list[Path], out_mp3: Path) -> None:
    ffmpeg = _get_ffmpeg()
    list_file = out_mp3.parent / "concat_list.txt"
    with open(list_file, "w", encoding="utf-8") as f:
        for seg in segments:
            safe = str(seg.resolve()).replace("\\", "/")
            f.write(f"file '{safe}'\n")

    cmd = [
        ffmpeg,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        str(out_mp3),
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


def _synth_elevenlabs(text: str, out_path: Path, api_key: str, voice_id: str) -> bool:
    """Optional cloned-voice synthesis via ElevenLabs API (uses your own voice_id)."""
    import requests

    model_id = os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2").strip() or "eleven_multilingual_v2"
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    resp = requests.post(
        url,
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        json={
            "text": text,
            "model_id": model_id,
            "voice_settings": {"stability": 0.45, "similarity_boost": 0.85, "style": 0.35},
        },
        timeout=60,
    )
    if not resp.ok:
        print(f"[TTS] ElevenLabs failed ({resp.status_code}): {resp.text[:200]} — falling back to edge-tts.")
        return False
    out_path.write_bytes(resp.content)
    return True


def synthesize_scenes(scenes: list[dict], work_dir: Path, fps: int = 30) -> dict:
    """Synthesize every scene separately for exact slide sync, then join into one track."""
    work_dir.mkdir(parents=True, exist_ok=True)
    voice = os.getenv("TTS_VOICE", "hi-IN-MadhurNeural").strip() or "hi-IN-MadhurNeural"
    rate = os.getenv("TTS_RATE", "+5%").strip() or "+5%"
    el_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    el_voice = os.getenv("ELEVENLABS_VOICE_ID", "").strip()

    seg_paths: list[Path] = []
    scene_timings: list[dict] = []
    all_words: list[dict] = []
    combined_env: list[float] = []
    cursor = 0.0

    for i, sc in enumerate(scenes):
        seg_mp3 = work_dir / f"scene_{i:02d}.mp3"
        words: list[dict] = []
        used_el = False
        if el_key and el_voice:
            try:
                used_el = _synth_elevenlabs(sc["voiceover"], seg_mp3, el_key, el_voice)
            except Exception as exc:
                print(f"[TTS] ElevenLabs error ({exc}) — falling back to edge-tts.")
        if not used_el:
            sc_rate, sc_pitch = EMOTION_PROFILES.get(sc.get("kind", "concept"), (rate, "+0Hz"))
            words = asyncio.run(_synth_segment(sc["voiceover"], seg_mp3, voice, sc_rate, sc_pitch))
        dur, env = _audio_envelope(seg_mp3, fps=fps)

        # Prefer clean Roman Hinglish captions (no broken Devanagari shaping in Pillow)
        cap_text = (sc.get("voiceover_roman") or "").strip() or devanagari_to_roman(sc["voiceover"])
        cap_tokens = cap_text.split()
        if not words or sc.get("voiceover_roman"):
            step = dur / max(1, len(cap_tokens))
            words = [
                {"word": tok, "start": j * step, "end": (j + 1) * step}
                for j, tok in enumerate(cap_tokens)
            ]
        else:
            for w in words:
                w["word"] = devanagari_to_roman(w["word"])

        for w in words:
            all_words.append({
                "word": w["word"],
                "start": cursor + w["start"],
                "end": cursor + w["end"],
            })

        scene_timings.append({
            "index": i,
            "start": cursor,
            "end": cursor + dur,
            "duration": dur,
        })
        combined_env.extend(env)
        seg_paths.append(seg_mp3)
        cursor += dur

    master_mp3 = work_dir / "voiceover.mp3"
    _concat_mp3(seg_paths, master_mp3)

    return {
        "audio_path": master_mp3,
        "duration": cursor,
        "scene_timings": scene_timings,
        "words": all_words,
        "envelope": combined_env,
    }

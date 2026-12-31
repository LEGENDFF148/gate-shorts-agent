"""Gemini free-tier script generator + 2-pass technical accuracy verifier."""
from __future__ import annotations

import json
import os
import random
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

VALID_POSES = ["neutral", "talking", "thinking", "pointing", "warning", "smug"]


def load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def pick_seed(slot: str, history: dict) -> dict:
    """Pick the next unused item based on slot ('morning' or 'evening')."""
    syllabus = load_json(DATA_DIR / "syllabus.json")
    pyqs = load_json(DATA_DIR / "pyq_bank.json")

    if slot == "morning":
        used_ids = set(history.get("used_pyq_ids", []))
        available_pyqs = [p for p in pyqs if p["id"] not in used_ids]
        if available_pyqs and random.random() < 0.65:
            item = random.choice(available_pyqs)
            return {"mode": "pyq", "pyq": item}

        # Otherwise generate a Concept / Formula Card from syllabus
        used_topics = set(history.get("used_topics", []))
        weighted_topics = []
        for s in syllabus["subjects"]:
            for t in s["topics"]:
                key = f"{s['name']}::{t}"
                if key not in used_topics:
                    weighted_topics.extend([(s["name"], t, key)] * s["weight"])
        if not weighted_topics:
            history["used_topics"] = []
            for s in syllabus["subjects"]:
                for t in s["topics"]:
                    weighted_topics.extend([(s["name"], t, f"{s['name']}::{t}")] * s["weight"])
        subj, topic, key = random.choice(weighted_topics)
        return {"mode": "concept", "subject": subj, "topic": topic, "topic_key": key}

    # Evening slot: Common Trap or AIR 63 Strategy Tip
    used_strats = set(history.get("used_strategies", []))
    available_strats = [s for s in syllabus["strategies"] if s not in used_strats]
    if available_strats and random.random() < 0.5:
        strat = random.choice(available_strats)
        return {"mode": "strategy", "strategy": strat}

    used_topics = set(history.get("used_topics", []))
    trap_candidates = []
    for s in syllabus["subjects"]:
        for t in s["topics"]:
            key = f"{s['name']}::{t}"
            if key not in used_topics:
                trap_candidates.extend([(s["name"], t, key)] * s["weight"])
    if not trap_candidates:
        s = random.choice(syllabus["subjects"])
        t = random.choice(s["topics"])
        trap_candidates = [(s["name"], t, f"{s['name']}::{t}")]
    subj, topic, key = random.choice(trap_candidates)
    return {"mode": "trap", "subject": subj, "topic": topic, "topic_key": key}


def _extract_json(text: str) -> dict:
    """Safely extract a JSON object from Gemini output."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            text = text[start : end + 1]
    return json.loads(text)


def _normalize_plan(plan: dict, seed: dict) -> dict:
    plan.setdefault("title", "GATE CSE Quick Tip")
    plan.setdefault("caption", "Daily GATE CSE prep by AIR 63. #GATECSE #GATE2027 #Shorts")
    plan.setdefault("tags", ["GATE CSE", "GATE", "CSE", "Computer Science", "Shorts"])
    plan.setdefault("subject", seed.get("subject") or seed.get("pyq", {}).get("subject", "GATE CSE"))
    plan.setdefault("mode", seed["mode"])

    scenes = plan.get("scenes", [])
    clean_scenes = []
    for idx, sc in enumerate(scenes):
        pose = sc.get("pose", "pointing")
        if pose not in VALID_POSES:
            pose = "pointing"
        bullets = sc.get("bullets") or []
        if isinstance(bullets, str):
            bullets = [bullets]
        clean_scenes.append({
            "kind": sc.get("kind", "content"),
            "badge": str(sc.get("badge", plan["subject"]))[:28],
            "heading": str(sc.get("heading", ""))[:90],
            "body": str(sc.get("body", ""))[:260],
            "bullets": [str(b)[:110] for b in bullets[:4]],
            "highlight": str(sc.get("highlight", ""))[:80],
            "pose": pose,
            "voiceover": str(sc.get("voiceover", "")).strip(),
        })
    plan["scenes"] = [s for s in clean_scenes if s["voiceover"]]
    plan["full_voiceover"] = " ".join(s["voiceover"] for s in plan["scenes"])
    plan["seed"] = seed
    return plan


def build_demo_plan(slot: str) -> dict:
    """Zero-API demo script so you can preview rendering immediately."""
    if slot == "morning":
        seed = {
            "mode": "pyq",
            "pyq": {
                "id": "demo_os_belady",
                "subject": "Operating Systems",
                "year": "Classic GATE Trap",
            },
        }
        return _normalize_plan({
            "title": "Belady's Anomaly Trap in 40 Seconds! | GATE CSE",
            "caption": (
                "90% students confuse FIFO vs LRU on Belady's Anomaly! "
                "Save this before your next mock test.\n\n"
                "#GATECSE #OperatingSystems #GATE #Shorts"
            ),
            "tags": ["GATE CSE", "Operating Systems", "Belady's Anomaly", "GATE PYQ", "Shorts"],
            "subject": "Operating Systems",
            "scenes": [
                {
                    "kind": "hook",
                    "badge": "AIR 63 • GATE CSE",
                    "heading": "Ye 2-Mark OS Trap\n90% Students Galat Karte Hain!",
                    "body": "Frames badhane par page faults BADH sakte hain?",
                    "bullets": [],
                    "highlight": "BELADY'S ANOMALY",
                    "pose": "smug",
                    "voiceover": "Wait! Agar memory frames badha dein, toh kya page faults badh sakte hain? GATE mein yeh classic 2-mark trap hai.",
                },
                {
                    "kind": "question",
                    "badge": "OPERATING SYSTEMS",
                    "heading": "Which algorithm(s) suffer from Belady's Anomaly?",
                    "body": "",
                    "bullets": [
                        "A) LRU",
                        "B) Optimal",
                        "C) FIFO",
                        "D) Both FIFO & LRU",
                    ],
                    "highlight": "Pick fast — 3 seconds!",
                    "pose": "thinking",
                    "voiceover": "Question dekho: Belady's Anomaly kis page replacement algorithm mein hoti hai? Option A LRU, B Optimal, C FIFO, ya D both FIFO and LRU?",
                },
                {
                    "kind": "answer",
                    "badge": "CORRECT ANSWER",
                    "heading": "Answer: C) FIFO",
                    "body": "LRU aur Optimal stack algorithms hain. Woh inclusion property follow karte hain!",
                    "bullets": [
                        "FIFO = Non-stack (Anomaly YES)",
                        "LRU & Optimal = Stack (Anomaly NO)",
                    ],
                    "highlight": "100% Exam Guaranteed Rule",
                    "pose": "pointing",
                    "voiceover": "Correct answer hai C, FIFO! Kyunki LRU aur Optimal stack algorithms hain jo inclusion property follow karte hain — unmein frames badhane se faults kabhi nahi badhte.",
                },
                {
                    "kind": "cta",
                    "badge": "SAVE & FOLLOW",
                    "heading": "Next Reel: Banker's Algorithm\nShortcut Trick!",
                    "body": "Daily 8 AM & 7 PM GATE CSE Shorts.",
                    "bullets": [],
                    "highlight": "Follow for AIR 63 notes",
                    "pose": "smug",
                    "voiceover": "Is trick ko save kar lo aur follow karo, kyunki roz subah aur shaam milengi aisi hi AIR 63 shortcuts!",
                },
            ],
        }, seed)

    seed = {"mode": "trap", "subject": "Algorithms", "topic": "Dijkstra negative weight trap"}
    return _normalize_plan({
        "title": "Why Dijkstra Fails on Negative Weights | AIR 63 Trap",
        "caption": "Never apply Dijkstra blindly when weights are negative! #GATECSE #Algorithms #Shorts",
        "tags": ["GATE CSE", "Algorithms", "Dijkstra", "GATE Tips", "Shorts"],
        "subject": "Algorithms",
        "scenes": [
            {
                "kind": "hook",
                "badge": "EVENING TRAP",
                "heading": "Dijkstra ko negative edge\npar MAT lagao!",
                "body": "Yeh galti seedha -2.66 marks ka jhatka deti hai.",
                "bullets": [],
                "highlight": "GREEDY TRAP",
                "pose": "warning",
                "voiceover": "Agar exam mein negative edge weight dikhe aur tumne Dijkstra laga diya, toh seedha do marks gaye!",
            },
            {
                "kind": "concept",
                "badge": "WHY IT FAILS",
                "heading": "Greedy Assumption Breaks",
                "body": "Ek baar vertex finalize ho gaya, Dijkstra dobara uska distance kam nahi karta.",
                "bullets": [
                    "Positive weights: safe & fast",
                    "Negative weights: use Bellman-Ford",
                    "Negative cycle: Bellman-Ford detects it",
                ],
                "highlight": "Bellman-Ford = O(V * E)",
                "pose": "pointing",
                "voiceover": "Reason simple hai: Dijkstra greedy hai. Ek baar node pop karke finalize kar diya toh baad ka negative edge us distance ko aur kam nahi kar sakta. Isliye wahan Bellman-Ford use karo.",
            },
            {
                "kind": "cta",
                "badge": "DAILY GATE PREP",
                "heading": "Comment: Bellman-Ford\nki time complexity?",
                "body": "Kal subah 8 AM naya PYQ milta hai!",
                "bullets": [],
                "highlight": "Subscribe / Follow",
                "pose": "smug",
                "voiceover": "Comment mein batao Bellman-Ford ki time complexity kya hoti hai, aur kal subah milte hain ek naye PYQ ke saath!",
            },
        ],
    }, seed)


def _draft_prompt(seed: dict, creator_name: str) -> str:
    mode = seed["mode"]
    if mode == "pyq":
        pyq = seed["pyq"]
        seed_desc = (
            f"MODE: Solved PYQ Walkthrough\n"
            f"Subject: {pyq['subject']}\n"
            f"Label: {pyq['year']}\n"
            f"Question: {pyq['question']}\n"
            f"Options: {json.dumps(pyq['options'], ensure_ascii=False)}\n"
            f"Verified Answer: {pyq['answer']}\n"
            f"Key Fact: {pyq['key_fact']}\n"
        )
    elif mode == "concept":
        seed_desc = (
            f"MODE: High-Yield Concept / Formula Card\n"
            f"Subject: {seed['subject']}\n"
            f"Topic: {seed['topic']}\n"
        )
    elif mode == "trap":
        seed_desc = (
            f"MODE: Common Exam Trap & Mistake\n"
            f"Subject: {seed['subject']}\n"
            f"Topic: {seed['topic']}\n"
        )
    else:
        seed_desc = (
            f"MODE: AIR 63 Strategy & Exam Mindset Tip\n"
            f"Strategy Topic: {seed['strategy']}\n"
        )

    return f"""You are writing a high-retention 35–50 second YouTube Short / Instagram Reel script for a GATE CSE topper ({creator_name}).

LANGUAGE:
- On-screen text (`title`, `heading`, `body`, `bullets`, `highlight`): crisp English / Roman Hinglish (clean ASCII formulas like O(n), Tt >= 2*Tp, V-E+F=2) so fonts render sharply.
- Spoken `voiceover`: write Hindi words in **Devanagari script** mixed naturally with **English CS technical terms** (example: "रुको! अगर exam में negative edge weight दिखे और तुमने Dijkstra लगा दिया, तो सीधे 2 marks गए!"). This makes Indian neural TTS sound 10x more natural, smooth, and human!

{seed_desc}

Return ONLY valid JSON with this exact schema:
{{
  "title": "Catchy YouTube Shorts title under 70 chars with GATE CSE keyword",
  "caption": "Engaging Instagram/YouTube caption with hook, quick takeaway, CTA, and 5–8 trending GATE CSE hashtags",
  "tags": ["GATE CSE", "short tag 2", "short tag 3", "short tag 4", "Shorts"],
  "subject": "Subject name or Strategy",
  "scenes": [
    {{
      "kind": "hook|question|concept|answer|cta",
      "badge": "SHORT UPPERCASE LABEL (max 24 chars)",
      "heading": "Punchy on-screen headline (max 55 chars, clean newline OK)",
      "body": "Optional 1-sentence supporting line (max 120 chars)",
      "bullets": ["Up to 4 short bullet/option strings (max 65 chars each)"],
      "highlight": "Optional glowing pill text (max 38 chars)",
      "pose": "one of: neutral, talking, thinking, pointing, warning, smug",
      "voiceover": "Natural Devanagari Hindi + English CS terms for this scene (1–2 punchy sentences, NO emojis, NO markdown)"
    }}
  ]
}}

RULES:
- Total scenes: 4 scenes (hook -> main/question -> answer/insight -> cta).
- Scene 1 (hook) MUST start with a sharp pattern-interrupt opener ("Ruko!", "90% students ye galti karte hain!", "2 marks free mein chahiye?") to stop the scroll in the first 1.5 seconds.
- Keep sentences short, energetic, punchy, and conversational — like talking directly to a friend prepping for GATE.
- Total spoken words across all voiceovers: 85–125 words (~35–48 seconds).
- Keep all math, complexities, formulas, and answer keys 100% technically accurate for GATE CSE.
- Write formulas in clean ASCII (like O(n), Tt >= 2*Tp, V-E+F=2) so fonts render crisply.
- Do NOT include markdown symbols like ** or ` inside voiceover or headings.
"""


def _verify_prompt(plan: dict, seed: dict) -> str:
    return f"""You are a strict GATE CSE faculty reviewer. Verify this Short/Reel script for 100% technical accuracy, clear Hinglish, and zero misleading claims.

Seed context: {json.dumps(seed, ensure_ascii=False)}
Draft JSON: {json.dumps(plan, ensure_ascii=False)}

Reply ONLY with valid JSON:
{{
  "approved": true,
  "issues": [],
  "corrected_plan": null
}}
If ANY technical fact, formula, time complexity, option, or answer is wrong or ambiguous, set "approved": false, list the issues, and provide the fixed JSON object in "corrected_plan" with the exact same schema.
"""


def generate_content(slot: str, demo: bool = False) -> dict:
    """Generate and accuracy-verify a complete video script plan."""
    if demo:
        return build_demo_plan(slot)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Add it to .env (or GitHub Secrets), "
            "or run with --demo to preview the renderer without an API key."
        )

    from google import genai

    model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    creator_name = os.getenv("CREATOR_NAME", "AIR 63").strip() or "AIR 63"

    history = load_json(DATA_DIR / "history.json")
    seed = pick_seed(slot, history)

    client = genai.Client(api_key=api_key)

    # Pass 1: Draft script & visual scene plan
    resp1 = client.models.generate_content(
        model=model_name,
        contents=_draft_prompt(seed, creator_name),
    )
    draft = _extract_json(resp1.text)

    # Pass 2: Independent accuracy verification
    resp2 = client.models.generate_content(
        model=model_name,
        contents=_verify_prompt(draft, seed),
    )
    verdict = _extract_json(resp2.text)

    if not verdict.get("approved", True) and isinstance(verdict.get("corrected_plan"), dict):
        draft = verdict["corrected_plan"]

    plan = _normalize_plan(draft, seed)
    if not plan["scenes"]:
        raise RuntimeError("Generated script had no valid scenes.")
    return plan


def record_history(plan: dict, yt_url: str | None = None, ig_url: str | None = None) -> None:
    """Append posted video to data/history.json so topics don't repeat."""
    history_path = DATA_DIR / "history.json"
    history = load_json(history_path)
    seed = plan.get("seed", {})

    if seed.get("mode") == "pyq" and seed.get("pyq", {}).get("id"):
        history.setdefault("used_pyq_ids", []).append(seed["pyq"]["id"])
    elif seed.get("topic_key"):
        history.setdefault("used_topics", []).append(seed["topic_key"])
    elif seed.get("mode") == "strategy" and seed.get("strategy"):
        history.setdefault("used_strategies", []).append(seed["strategy"])

    from datetime import datetime, timezone

    history.setdefault("posted", []).append({
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "title": plan.get("title"),
        "subject": plan.get("subject"),
        "mode": plan.get("mode"),
        "yt_url": yt_url,
        "ig_url": ig_url,
    })
    save_json(history_path, history)

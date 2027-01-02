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


def _load_subject_multipliers() -> dict[str, float]:
    """Read optional analytics-driven topic multipliers from data/weights.json."""
    wpath = DATA_DIR / "weights.json"
    if not wpath.exists():
        return {}
    try:
        data = load_json(wpath)
        return {k: float(v) for k, v in data.get("subject_multipliers", {}).items()}
    except Exception:
        return {}


def _next_series_label(mode: str, history: dict) -> str:
    """Compute recurring series episode number (e.g. 'GATE TRAP #4')."""
    posted = history.get("posted", [])
    count = sum(1 for item in posted if item.get("mode") == mode) + 1
    labels = {
        "pyq": f"1-MIN PYQ #{count}",
        "concept": f"FORMULA CARD #{count}",
        "trap": f"GATE TRAP #{count}",
        "strategy": f"AIR 63 TIP #{count}",
    }
    return labels.get(mode, f"GATE CSE #{count}")


def _weighted_topic_choice(syllabus: dict, used_topics: set[str], multipliers: dict[str, float]) -> tuple[str, str, str]:
    candidates = []
    for s in syllabus["subjects"]:
        mult = max(0.5, min(3.0, multipliers.get(s["name"], 1.0)))
        w = max(1, int(round(s["weight"] * mult)))
        for t in s["topics"]:
            key = f"{s['name']}::{t}"
            if key not in used_topics:
                candidates.extend([(s["name"], t, key)] * w)
    if not candidates:
        for s in syllabus["subjects"]:
            for t in s["topics"]:
                candidates.extend([(s["name"], t, f"{s['name']}::{t}")] * s["weight"])
    return random.choice(candidates)


def pick_seed(slot: str, history: dict) -> dict:
    """Pick the next unused item based on slot ('morning', 'afternoon', or 'evening')."""
    syllabus = load_json(DATA_DIR / "syllabus.json")
    pyqs = load_json(DATA_DIR / "pyq_bank.json")
    multipliers = _load_subject_multipliers()
    used_topics = set(history.get("used_topics", []))

    if slot == "morning":
        used_ids = set(history.get("used_pyq_ids", []))
        available_pyqs = [p for p in pyqs if p["id"] not in used_ids]
        if available_pyqs:
            item = random.choice(available_pyqs)
            return {
                "mode": "pyq",
                "pyq": item,
                "series_label": _next_series_label("pyq", history),
            }
        subj, topic, key = _weighted_topic_choice(syllabus, used_topics, multipliers)
        return {
            "mode": "concept",
            "subject": subj,
            "topic": topic,
            "topic_key": key,
            "series_label": _next_series_label("concept", history),
        }

    if slot == "afternoon":
        subj, topic, key = _weighted_topic_choice(syllabus, used_topics, multipliers)
        return {
            "mode": "concept",
            "subject": subj,
            "topic": topic,
            "topic_key": key,
            "series_label": _next_series_label("concept", history),
        }

    # Evening slot: Common Trap or AIR 63 Strategy Tip
    used_strats = set(history.get("used_strategies", []))
    available_strats = [s for s in syllabus["strategies"] if s not in used_strats]
    if available_strats and random.random() < 0.45:
        strat = random.choice(available_strats)
        return {
            "mode": "strategy",
            "strategy": strat,
            "series_label": _next_series_label("strategy", history),
        }

    subj, topic, key = _weighted_topic_choice(syllabus, used_topics, multipliers)
    return {
        "mode": "trap",
        "subject": subj,
        "topic": topic,
        "topic_key": key,
        "series_label": _next_series_label("trap", history),
    }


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
    plan.setdefault("series_label", seed.get("series_label", "GATE CSE"))
    plan.setdefault("pinned_comment", "")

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
            "voiceover_roman": str(sc.get("voiceover_roman", "")).strip(),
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
            "series_label": "1-MIN PYQ #1",
            "pyq": {
                "id": "demo_os_belady",
                "subject": "Operating Systems",
                "year": "Classic GATE Trap",
            },
        }
        return _normalize_plan({
            "title": "Belady's Anomaly Trap! 92% Students Get This Wrong | GATE CSE",
            "caption": (
                "92% students confuse FIFO vs LRU on Belady's Anomaly! "
                "Comment A/B/C/D before the timer hits zero.\n\n"
                "#GATECSE #OperatingSystems #GATE #GATE2027 #Shorts #CS"
            ),
            "tags": ["GATE CSE", "Operating Systems", "Belady's Anomaly", "GATE PYQ", "Shorts"],
            "subject": "Operating Systems",
            "pinned_comment": (
                "Quick Rule: Stack algorithms (LRU, Optimal) NEVER show Belady's Anomaly.\n"
                "Bonus: Does MRU satisfy the inclusion property? Reply below!"
            ),
            "scenes": [
                {
                    "kind": "hook",
                    "badge": "92% MISS THIS",
                    "heading": "Ye 2-Mark OS Trap\n92% Galat Karte Hain!",
                    "body": "Frames badhane par page faults BADH sakte hain?",
                    "bullets": [],
                    "highlight": "-2.66 MARKS TRAP",
                    "pose": "smug",
                    "voiceover": "रुको! अगर memory frames बढ़ा दें, तो क्या page faults बढ़ सकते हैं? GATE में यही trap सीधे दो marks उड़ा देता है।",
                },
                {
                    "kind": "question",
                    "badge": "COMMENT A / B / C / D",
                    "heading": "Which algorithm(s) suffer from Belady's Anomaly?",
                    "body": "",
                    "bullets": [
                        "A) LRU",
                        "B) Optimal",
                        "C) FIFO",
                        "D) Both FIFO & LRU",
                    ],
                    "highlight": "Comment A/B/C/D fast!",
                    "pose": "thinking",
                    "voiceover": "जल्दी comment में अपना answer लिखो। Belady's Anomaly किस algorithm में होती है? A, B, C, या D?",
                },
                {
                    "kind": "answer",
                    "badge": "EXACT ANSWER",
                    "heading": "Answer: C) FIFO",
                    "body": "LRU aur Optimal stack algorithms hain — inclusion property follow karte hain!",
                    "bullets": [
                        "FIFO = Non-stack (Anomaly YES)",
                        "LRU & Optimal = Stack (Anomaly NO)",
                    ],
                    "highlight": "100% Exam Rule",
                    "pose": "pointing",
                    "voiceover": "सही जवाब है C, FIFO! क्योंकि LRU और Optimal stack algorithms हैं — उनमें frames बढ़ाने से page faults कभी नहीं बढ़ते।",
                },
                {
                    "kind": "cta",
                    "badge": "SAVE & LOOP",
                    "heading": "Save Before Your\nNext Mock Test!",
                    "body": "Tag a friend who still confuses FIFO & LRU.",
                    "bullets": [],
                    "highlight": "Follow for AIR 63 notes",
                    "pose": "smug",
                    "voiceover": "इसे save कर लो और दोस्त को tag करो। क्योंकि ये सवाल फिर आने वाला है, तो अब एक बार फिर से सुनो...",
                },
            ],
        }, seed)

    if slot == "afternoon":
        seed = {
            "mode": "concept",
            "series_label": "FORMULA CARD #1",
            "subject": "COA",
            "topic": "Cache Mapping (Tag, Index, Offset bits)",
        }
        return _normalize_plan({
            "title": "Cache Tag-Index-Offset Trick in 30s! | GATE CSE COA",
            "caption": (
                "Stop wasting 3 minutes on cache mapping questions! Save this 1-line breakdown.\n\n"
                "#GATECSE #COA #ComputerArchitecture #GATE2027 #Shorts"
            ),
            "tags": ["GATE CSE", "COA", "Cache Mapping", "GATE Formulas", "Shorts"],
            "subject": "COA",
            "pinned_comment": "Formula: Physical Address Bits = Tag + Index + Block Offset. Try a 4-way set associative example in replies!",
            "scenes": [
                {
                    "kind": "hook",
                    "badge": "FORMULA CARD",
                    "heading": "Cache Mapping ke\n2 Marks 10 Second Mein!",
                    "body": "Tag + Index + Offset = Physical Address.",
                    "bullets": [],
                    "highlight": "HIGH WEIGHTAGE COA",
                    "pose": "pointing",
                    "voiceover": "रुको! Cache mapping के numerical में time waste करना बंद करो, क्योंकि सिर्फ तीन numbers से answer निकलता है।",
                },
                {
                    "kind": "concept",
                    "badge": "THE 3-PART SPLIT",
                    "heading": "Split Physical Address",
                    "body": "Hamesha RIGHT se LEFT calculate karo — zero confusion!",
                    "bullets": [
                        "Offset = log2(Block Size)",
                        "Index = log2(Number of Sets)",
                        "Tag = Total Bits - Index - Offset",
                    ],
                    "highlight": "Right -> Left Rule",
                    "pose": "pointing",
                    "voiceover": "हमेशा right से left चलो। पहले Block Offset निकालो, फिर Sets से Index, और जो बच जाए वही तुम्हारा Tag bits है।",
                },
                {
                    "kind": "answer",
                    "badge": "SHORTCUT CHECK",
                    "heading": "Direct vs Set-Associative",
                    "body": "Direct mapped bas 1-way set associative hi hai!",
                    "bullets": [
                        "Direct: Sets = Cache Blocks",
                        "K-way: Sets = Blocks / K",
                        "Fully Assoc: Index = 0 bits",
                    ],
                    "highlight": "Screenshot This!",
                    "pose": "smug",
                    "voiceover": "याद रखो, direct mapped में K equal 1 होता है, और fully associative में index bits zero होते हैं।",
                },
                {
                    "kind": "cta",
                    "badge": "SAVE FOR REVISION",
                    "heading": "Comment: Offset bits\nfor 64B Block?",
                    "body": "Daily 3x GATE CSE Shorts by AIR 63.",
                    "bullets": [],
                    "highlight": "Save • Share • Follow",
                    "pose": "smug",
                    "voiceover": "Comment में बताओ 64 byte block के लिए offset bits कितने होंगे, और save कर लो revision के लिए!",
                },
            ],
        }, seed)

    seed = {
        "mode": "trap",
        "series_label": "GATE TRAP #1",
        "subject": "Algorithms",
        "topic": "Dijkstra negative weight trap",
    }
    return _normalize_plan({
        "title": "Why Dijkstra Fails on Negative Weights | AIR 63 Trap",
        "caption": "Never apply Dijkstra blindly when weights are negative! #GATECSE #Algorithms #Shorts",
        "tags": ["GATE CSE", "Algorithms", "Dijkstra", "GATE Tips", "Shorts"],
        "subject": "Algorithms",
        "pinned_comment": "Dijkstra = O((V+E) log V) [no negative edges]. Bellman-Ford = O(V*E) [handles negative edges & detects negative cycles].",
        "scenes": [
            {
                "kind": "hook",
                "badge": "EVENING TRAP",
                "heading": "Dijkstra ko negative edge\npar MAT lagao!",
                "body": "Yeh galti seedha -2.66 marks ka jhatka deti hai.",
                "bullets": [],
                "highlight": "GREEDY TRAP",
                "pose": "warning",
                "voiceover": "रुको! अगर exam में negative edge weight दिखे और तुमने Dijkstra लगा दिया, तो सीधे दो marks गए!",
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
                "voiceover": "Reason simple है, Dijkstra greedy है। एक बार node finalize हुआ तो बाद का negative edge उसे छोटा नहीं कर सकता, इसलिए Bellman-Ford लगाओ।",
            },
            {
                "kind": "cta",
                "badge": "DAILY GATE PREP",
                "heading": "Comment: Bellman-Ford\nki time complexity?",
                "body": "Kal subah 7:30 AM naya PYQ milta hai!",
                "bullets": [],
                "highlight": "Subscribe / Follow",
                "pose": "smug",
                "voiceover": "Comment में बताओ Bellman-Ford की time complexity क्या है, और अगली बार exam में...",
            },
        ],
    }, seed)


def _draft_prompt(seed: dict, creator_name: str, recent_titles: list[str] | None = None) -> str:
    mode = seed["mode"]
    avoid_block = ""
    if recent_titles:
        listed = "\n".join(f"- {t}" for t in recent_titles[-30:])
        avoid_block = (
            "\nALREADY PUBLISHED VIDEOS (STRICT — DO NOT REPEAT any of these topics, questions, or angles; "
            "pick a completely fresh sub-topic, numerical example, or twist!):\n"
            f"{listed}\n"
        )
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

{seed_desc}{avoid_block}

Return ONLY valid JSON with this exact schema:
{{
  "title": "Catchy YouTube Shorts title under 70 chars with GATE CSE keyword",
  "caption": "Engaging Instagram/YouTube caption with hook, quick takeaway, CTA, and 5–8 trending GATE CSE hashtags",
  "tags": ["GATE CSE", "short tag 2", "short tag 3", "short tag 4", "Shorts"],
  "subject": "Subject name or Strategy",
  "pinned_comment": "A crisp 2-line pinned comment with the key formula/rule + 1 bonus practice question to drive comments",
    "scenes": [
    {{
      "kind": "hook|question|concept|deep_dive|trap_check|answer|cta",
      "badge": "SHORT UPPERCASE LABEL (max 24 chars)",
      "heading": "Punchy on-screen headline (max 55 chars, clean newline OK)",
      "body": "Clear explanatory line (max 150 chars)",
      "bullets": ["Up to 4 short step-by-step / option / takeaway strings (max 65 chars each)"],
      "highlight": "Optional glowing pill text (max 38 chars)",
      "pose": "one of: neutral, talking, thinking, pointing, warning, smug",
      "voiceover": "Natural Devanagari Hindi + English CS terms for this scene (2 crisp teaching sentences, NO emojis, NO markdown)",
      "voiceover_roman": "Exact same spoken sentence written in clean Roman Hinglish for on-screen captions (e.g. 'Ruko! Agar exam mein...')"
    }}
  ]
}}

RULES:
- Series label for this video is: {seed.get("series_label", "GATE CSE")} (weave it into the hook/badge!).
- Total scenes: **5 to 6 scenes** so the explanation is genuinely DETAILED & complete (NOT rushed!):
  1. `hook` — Sharp pattern-interrupt opener ("रुको!", "92% students ये गलती करते हैं!", "2 marks free में चाहिए?") + bold stakes badge ("92% MISS THIS" / "-2.66 MARKS TRAP").
  2. `question` or `concept` — Exact GATE question (invite viewers to comment A/B/C/D!) OR core formula/definition.
  3. `deep_dive` — **Step-by-step intuition & WHY it works** with a concrete mini-example or calculation (so students genuinely UNDERSTAND instead of memorizing!).
  4. `trap_check` — The #1 silly mistake students make on this exact topic in the exam hall.
  5. `answer` — Clean, screenshot-worthy final answer / rule / formula card.
  6. `cta` — **GIVE REAL VALUE so viewers follow & become regulars:** promise a concrete benefit (e.g., "Follow for 1 daily GATE formula card + PYQ breakdown by AIR 63", "Comment 'NOTES' for the revision checklist", or "Save this for your last-week revision!").
- Keep sentences energetic, friendly, crystal-clear, and accurate — like a topper friend tutoring you personally.
- Total spoken words across all voiceovers: 110–155 words (~44–56 seconds, stays cleanly under 60s!).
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
    recent_titles = [
        item.get("title", "")
        for item in history.get("posted", [])
        if item.get("title")
    ]

    client = genai.Client(api_key=api_key)

    # Pass 1: Draft script & visual scene plan (avoiding all previously posted videos)
    resp1 = client.models.generate_content(
        model=model_name,
        contents=_draft_prompt(seed, creator_name, recent_titles=recent_titles),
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
        history.setdefault("used_pyq_ids", [])
        if seed["pyq"]["id"] not in history["used_pyq_ids"]:
            history["used_pyq_ids"].append(seed["pyq"]["id"])
    elif seed.get("topic_key"):
        history.setdefault("used_topics", [])
        if seed["topic_key"] not in history["used_topics"]:
            history["used_topics"].append(seed["topic_key"])
    elif seed.get("mode") == "strategy" and seed.get("strategy"):
        history.setdefault("used_strategies", [])
        if seed["strategy"] not in history["used_strategies"]:
            history["used_strategies"].append(seed["strategy"])

    title_norm = (plan.get("title") or "").strip().lower()
    if title_norm:
        history.setdefault("used_titles", [])
        if title_norm not in history["used_titles"]:
            history["used_titles"].append(title_norm)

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

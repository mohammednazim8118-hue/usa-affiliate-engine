import os
import json
import requests

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")

def call_gemini(prompt: str) -> dict:
    domain = ".".join(["generativelanguage", "googleapis", "com"])
    path = "/".join(["v1beta", "models", "gemini-3-flash-preview:generateContent"])
    url = f"https://{domain}/{path}?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }
    res = requests.post(url, json=payload, timeout=30)
    res.raise_for_status()
    return json.loads(res.json()["candidates"][0]["content"]["parts"][0]["text"])

def call_groq(prompt: str) -> dict:
    domain = ".".join(["api", "groq", "com"])
    path = "/".join(["openai", "v1", "chat", "completions"])
    url = f"https://{domain}/{path}"
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "openai/gpt-oss-120b",
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {"type": "json_object"},
        "temperature": 0.7
    }
    res = requests.post(url, headers=headers, json=payload, timeout=30)
    res.raise_for_status()
    return json.loads(res.json()["choices"][0]["message"]["content"])

def ask_llm(prompt: str) -> dict:
    try:
        return call_gemini(prompt)
    except Exception as e:
        print(f"[LLM Failover] Gemini failed ({e}), switching to GroqCloud...")
        return call_groq(prompt)

def ensure_situations(niche: dict, global_settings: dict) -> bool:
    completed = set(niche.get("completed_situations", []))
    unrun = [s for s in niche.get("situations", []) if s["id"] not in completed]
    if unrun:
        return False

    past_titles = [s["title"] for s in niche.get("situations", [])]
    tools = niche.get("enriched_tools", [])
    prompt = f"""
You are a United States consumer finance strategist for "{niche['niche_name']}".
Target Region: {global_settings['target_region']} ({global_settings['target_currency']}).
Available Approved Tools: {json.dumps([t['name'] for t in tools])}
Avoid repeating these past situations: {json.dumps(past_titles)}

Create 10 brand-new, hyper-specific USA buyer situations where DIFFERENT tools from the list win #1 depending on everyday US spending habits, payout speed, or store compatibility.
Return ONLY valid JSON:
{{
  "situations": [
    {{
      "id": "unique_snake_case_id",
      "title": "Specific USA buyer situation",
      "key_criteria": "3 metrics that determine the #1 US winner"
    }}
  ]
}}
"""
    new_sits = ask_llm(prompt).get("situations", [])
    niche.setdefault("situations", []).extend(new_sits)
    return True

def generate_situational_script(niche: dict, global_settings: dict) -> tuple[dict, str, list]:
    tools = niche.get("enriched_tools", [])
    if len(tools) < 2:
        raise ValueError(f"Need at least 2 approved tools in {niche['niche_id']}")

    completed = set(niche.get("completed_situations", []))
    situation = next(s for s in niche["situations"] if s["id"] not in completed)
    compared_tools = tools[:4]
    used_kw = ", ".join(niche.get("used_keywords", [])) or "None"

    prompt = f"""
You are a high-retention United States affiliate video scriptwriter for "{niche['niche_name']}".
{global_settings['seo_region_rules']}

TODAY'S SPECIFIC USA BUYER SITUATION:
{json.dumps(situation, indent=2)}

APPROVED USA TOOLS TO COMPARE HEAD-TO-HEAD (NO SINGLE HERO BIAS—JUDGE FAIRLY FOR THIS SITUATION):
{json.dumps(compared_tools, indent=2)}

ALREADY USED COMMENT KEYWORDS (DO NOT REUSE):
{used_kw}

STRICT 60-SECOND TIMING & SCRIPT STRUCTURE (~145-155 words total):
- ACT 1 — Situation Hook & Contenders (0–20s, ~50 words): Hook US viewers directly with today's real-life situation ("{situation['title']}"), explain what actually matters ({situation['key_criteria']}), and introduce the {len(compared_tools)} apps being tested today without declaring a winner yet.
- ACT 2 — Head-to-Head Comparison (20–50s, ~75 words): Contrast all {len(compared_tools)} apps directly against each other on US payout speed, supported stores/cards, fees, and drawbacks for this exact situation. Keep suspense—DO NOT reveal the #1 winner yet.
- ACT 3 — The Final Rank Chart Reveal (50–55s, ~15 words): Announce the final leaderboard ranking all {len(compared_tools)} apps from #1 down for "{situation['title']}".
- ACT 4 — Keyword CTA (55–60s, ~12 words): Tell viewers to comment the exact uppercase keyword below to get the direct USA links for all ranked apps.

ADDITIONAL RULES:
- Never mention credit cards, interest rates, loans, or BNPL.
- Invent 1 fresh, single-word uppercase alphanumeric keyword (5-8 chars, easy to spell) NOT in the used list.
- Generate 9 vertical 9:16 image prompts (3 for Act 1, 5 for Act 2, 1 clean dark background for Acts 3-4) matching: "{niche['visual_style']}".
- Optimize `seo_title`, `seo_description`, and `hashtags` specifically for United States search traffic.

Return ONLY valid JSON with these exact top-level keys:
{{
  "keyword": "GASBACK",
  "rank_chart": [
    "#1 Winner App - Best for {situation['title']}",
    "#2 Runner Up App - Best Alternative",
    "#3 Third App - Situational Pick"
  ],
  "acts": {{
    "act1_0_20s": "Spoken text for 0-20s...",
    "act2_20_50s": "Spoken text for 20-50s...",
    "act3_50_55s": "Spoken text for 50-55s rank chart reveal...",
    "act4_55_60s": "Spoken text for 55-60s keyword CTA..."
  }},
  "image_prompts": ["prompt 1", "prompt 2", "prompt 3", "prompt 4", "prompt 5", "prompt 6", "prompt 7", "prompt 8", "prompt 9"],
  "seo_title": "Best USA Cashback App for {situation['title']}? (Ranked)",
  "seo_description": "2-sentence USA comparison summary + #USA hashtags",
  "hashtags": ["#CashbackApps", "#MoneySavingTipsUSA", "#PersonalFinanceUSA", "#DebitRewards", "#FintechUSA"]
}}
"""
    data = ask_llm(prompt)

    # Normalize keys safely in case failover LLM renames or shortens lists
    prompts = data.get("image_prompts") or data.get("images") or data.get("prompts") or []
    while len(prompts) < 9:
        prompts.append(niche["visual_style"])
    data["image_prompts"] = prompts[:9]
    data.setdefault("keyword", "CASHUSA")
    data.setdefault("rank_chart", [f"#{i+1} {t['name']}" for i, t in enumerate(compared_tools)])
    data.setdefault("seo_title", f"Best USA Cashback App for {situation['title']}")
    data.setdefault("seo_description", f"Comparing top USA debit cashback apps for {situation['title']}.")
    data.setdefault("hashtags", ["#CashbackApps", "#PersonalFinanceUSA", "#MoneySavingTipsUSA"])

    return data, situation["id"], compared_tools

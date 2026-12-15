import os
import re
import json
import requests
from llm_router import ask_llm

IMPACT_ACCOUNT_SID = os.environ.get("IMPACT_ACCOUNT_SID")
IMPACT_AUTH_TOKEN = os.environ.get("IMPACT_AUTH_TOKEN")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

def send_reminder(message: str):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print(f"[REMINDER LOG] {message}")
        return
    url = f"https://telegram.org{TELEGRAM_BOT_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": message}, timeout=15)

def try_impact_api_link(merchant_domain: str) -> str | None:
    if not IMPACT_ACCOUNT_SID or not IMPACT_AUTH_TOKEN:
        return None
    try:
        campaigns_url = f"https://impact.com{IMPACT_ACCOUNT_SID}/Campaigns"
        res = requests.get(
            campaigns_url,
            auth=(IMPACT_ACCOUNT_SID, IMPACT_AUTH_TOKEN),
            headers={"Accept": "application/json"},
            params={"InsertionOrderStatus": "Active"},
            timeout=20
        )
        res.raise_for_status()
        for camp in res.json().get("Campaigns", []):
            if merchant_domain.lower() in camp.get("AdvertiserUrl", "").lower():
                camp_id = camp["Id"]
                link_url = f"https://impact.com{IMPACT_ACCOUNT_SID}/Programs/{camp_id}/TrackingLinks"
                link_res = requests.post(
                    link_url,
                    auth=(IMPACT_ACCOUNT_SID, IMPACT_AUTH_TOKEN),
                    headers={"Accept": "application/json"},
                    data={"Type": "Regular", "DeepLink": f"https://{merchant_domain}"},
                    timeout=20
                )
                link_res.raise_for_status()
                return link_res.json().get("TrackingLink")
    except Exception as e:
        print(f"[Impact API] Could not auto-mint link for {merchant_domain}: {e}")
    return None

def discover_new_tools(niche: dict) -> bool:
    existing_names = [t["name"] for t in niche.get("enriched_tools", [])]
    pending_names = [t["name"] for t in niche.get("manual_action_required", [])]
    already_known = existing_names + pending_names

    prompt = f"""
{niche['discovery_prompt']}

Already in our database (DO NOT REPEAT): {json.dumps(already_known)}

Find up to 2 new, real, compliant United States apps/platforms that strictly follow the compliance rules above.
Return ONLY valid JSON:
{{
  "discovered": [
    {{
      "name": "App Name",
      "merchant_domain": "example.com",
      "likely_network": "impact | rakuten | cj | direct_referral",
      "price": "Free or monthly cost in USD",
      "strengths": "Top 2 USA-specific features",
      "weakness": "Main limitation or payout threshold"
    }}
  ]
}}
"""
    results = ask_llm(prompt).get("discovered", [])
    db_updated = False

    for app in results:
        slug = re.sub(r"[^a-z0-9]", "", app["name"].lower())
        auto_link = try_impact_api_link(app["merchant_domain"]) if app["likely_network"] == "impact" else None

        if auto_link:
            niche["enriched_tools"].append({
                "id": slug,
                "name": app["name"],
                "network": app["likely_network"],
                "merchant_domain": app["merchant_domain"],
                "price": app["price"],
                "strengths": app["strengths"],
                "weakness": app["weakness"],
                "affiliate_link": auto_link
            })
        else:
            niche.setdefault("manual_action_required", []).append({
                "name": app["name"],
                "merchant_domain": app["merchant_domain"],
                "likely_network": app["likely_network"],
                "status": "Awaiting manual affiliate link"
            })
            send_reminder(
                f"Manual Affiliate Link Needed ({niche['niche_name']}):\n"
                f"App: {app['name']} ({app['merchant_domain']})\n"
                f"Network: {app['likely_network']}\n"
                f"Action: Grab your affiliate link and add it to enriched_tools in products_db.json."
            )
        db_updated = True

    return db_updated

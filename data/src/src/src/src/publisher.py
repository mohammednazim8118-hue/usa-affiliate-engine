import os
import json
import requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

CF_ACCOUNT_ID = os.environ.get("CF_ACCOUNT_ID")
CF_API_TOKEN = os.environ.get("CF_API_TOKEN")
CF_KV_NAMESPACE_ID = os.environ.get("CF_KV_NAMESPACE_ID")

def register_keyword_in_kv(niche_id: str, keyword: str, compared_tools: list, rank_chart: list):
    """Stores the dynamic keyword and ranked affiliate links in Cloudflare KV for auto-DM replies."""
    if not CF_KV_NAMESPACE_ID:
        print(f"[KV Skip] No KV namespace set. Keyword {keyword} ready.")
        return

    links_text = "\n".join([f"• {t['name']}: {t['affiliate_link']}" for t in compared_tools])
    chart_text = "\n".join(rank_chart)
    dm_payload = (
        f"Here are the ranked USA tools from today's comparison:\n\n"
        f"{chart_text}\n\n"
        f"Direct Links:\n{links_text}\n\n"
        f"(Disclosure: Affiliate links—we may earn a commission at no extra cost to you.)"
    )

    kv_key = f"{niche_id}:{keyword.upper()}"
    domain = ".".join(["api", "cloudflare", "com"])
    url = f"https://{domain}/client/v4/accounts/{CF_ACCOUNT_ID}/storage/kv/namespaces/{CF_KV_NAMESPACE_ID}/values/{kv_key}"
    headers = {"Authorization": f"Bearer {CF_API_TOKEN}", "Content-Type": "application/json"}
    res = requests.put(url, headers=headers, data=json.dumps({"dm_payload": dm_payload}), timeout=20)
    res.raise_for_status()

def upload_to_youtube(video_path: str, script_data: dict, compared_tools: list, yt_project: str, yt_secret_name: str):
    """Uploads Short to YouTube and posts a pinned comment with all ranked USA affiliate links."""
    client_id = os.environ.get(f"{yt_project}_CLIENT_ID")
    client_secret = os.environ.get(f"{yt_project}_CLIENT_SECRET")
    refresh_token = os.environ.get(yt_secret_name)

    if not all([client_id, client_secret, refresh_token]):
        print(f"[YouTube Skip] Missing OAuth secrets for {yt_secret_name}. Video built at {video_path}")
        return None

    oauth_domain = ".".join(["oauth2", "googleapis", "com"])
    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri=f"https://{oauth_domain}/token",
        client_id=client_id,
        client_secret=client_secret
    )
    youtube = build("youtube", "v3", credentials=creds)

    tags = [h.replace("#", "") for h in script_data.get("hashtags", [])]
    body = {
        "snippet": {
            "title": script_data["seo_title"][:95],
            "description": f"{script_data['seo_description']}\n\n#Shorts #USA",
            "tags": tags,
            "categoryId": "22"
        },
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
    }

    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
    response = youtube.videos().insert(part="snippet,status", body=body, media_body=media).execute()
    video_id = response["id"]

    links_list = "\n".join([f"{line} -> {compared_tools[idx]['affiliate_link']}" for idx, line in enumerate(script_data["rank_chart"]) if idx < len(compared_tools)])
    comment_text = (
        f"🇺🇸 RANKED USA LINKS FROM TODAY'S COMPARISON:\n\n"
        f"{links_list}\n\n"
        f"Disclosure: Links above are affiliate links. We may earn a commission at no extra cost to you."
    )
    youtube.commentThreads().insert(
        part="snippet",
        body={
            "snippet": {
                "videoId": video_id,
                "topLevelComment": {"snippet": {"textOriginal": comment_text}}
            }
        }
    ).execute()
    print(f"[YouTube Live] Published https://youtube.com{video_id}")
    return video_id

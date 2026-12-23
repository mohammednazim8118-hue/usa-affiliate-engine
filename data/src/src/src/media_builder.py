import os
import base64
import asyncio
import subprocess
import requests
import edge_tts

CF_ACCOUNT_ID = os.environ.get("CF_ACCOUNT_ID")
CF_API_TOKEN = os.environ.get("CF_API_TOKEN")

def generate_cf_image(prompt: str, output_path: str):
    domain = ".".join(["api", "cloudflare", "com"])
    url = f"https://{domain}/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    headers = {"Authorization": f"Bearer {CF_API_TOKEN}", "Content-Type": "application/json"}
    clean_prompt = str(prompt)[:500]
    res = requests.post(url, headers=headers, json={"prompt": clean_prompt}, timeout=45)
    if not res.ok:
        raise RuntimeError(f"Cloudflare AI Error {res.status_code}: {res.text}")
    img_b64 = res.json()["result"]["image"]
    with open(output_path, "wb") as f:
        f.write(base64.b64decode(img_b64))

async def generate_voice_and_subs(full_script: str, voice_id: str, audio_path: str, srt_path: str):
    communicate = edge_tts.Communicate(full_script, voice_id, rate="+5%")
    submaker = edge_tts.SubMaker()
    with open(audio_path, "wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)
    srt_content = submaker.get_srt().strip()
    if not srt_content:
        srt_content = f"1\n00:00:00,000 --> 00:00:50,000\n{full_script[:120]}...\n"
    with open(srt_path, "w", encoding="utf-8") as srt_file:
        srt_file.write(srt_content + "\n")

def build_video(script_data: dict, voice_id: str, work_dir: str = "/tmp/video_build") -> str:
    os.makedirs(work_dir, exist_ok=True)
    acts = script_data["acts"]
    full_script = f"{acts['act1_0_20s']} {acts['act2_20_50s']} {acts['act3_50_55s']} {acts['act4_55_60s']}"

    audio_path = f"{work_dir}/voice.mp3"
    srt_path = f"{work_dir}/subs.srt"
    asyncio.run(generate_voice_and_subs(full_script, voice_id, audio_path, srt_path))

    img_paths = []
    for idx, prompt in enumerate(script_data["image_prompts"][:9]):
        p = f"{work_dir}/img_{idx}.png"
        generate_cf_image(prompt, p)
        img_paths.append(p)

    concat_file = f"{work_dir}/frames.txt"
    with open(concat_file, "w") as f:
        for i in range(8):
            f.write(f"file '{img_paths[i]}'\nduration 6.25\n")
        f.write(f"file '{img_paths[8]}'\nduration 10.0\n")
        f.write(f"file '{img_paths[8]}'\n")

    chart_text = "\\n".join(script_data["rank_chart"]).replace(":", "\\:").replace("'", "")
    keyword = script_data["keyword"].replace("'", "")
    final_mp4 = f"{work_dir}/final_short.mp4"

    vf_filter = (
        f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
        f"subtitles={srt_path}:force_style='Alignment=2,FontSize=16,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,MarginV=180',"
        f"drawtext=text='UPDATED USA RANK CHART\\n\\n{chart_text}':fontcolor=white:fontsize=44:box=1:boxcolor=black@0.85:boxborderw=30:x=(w-text_w)/2:y=(h-text_h)/2:enable='between(t,50,55)',"
        f"drawtext=text='COMMENT\\n{keyword}\\nFOR ALL USA LINKS':fontcolor=yellow:fontsize=62:box=1:boxcolor=black@0.9:boxborderw=35:x=(w-text_w)/2:y=(h-text_h)/2:enable='between(t,55,60)'"
    )

    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_file,
        "-i", audio_path, "-vf", vf_filter,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "128k", "-shortest", final_mp4
    ]
    subprocess.run(cmd, check=True)
    return final_mp4

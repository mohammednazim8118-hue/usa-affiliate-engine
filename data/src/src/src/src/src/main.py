import json
import shutil
import datetime
from discovery_and_links import discover_new_tools
from llm_router import ensure_situations, generate_situational_script
from media_builder import build_video
from publisher import register_keyword_in_kv, upload_to_youtube

DB_PATH = "data/products_db.json"

def run_pipeline():
    with open(DB_PATH, "r", encoding="utf-8") as f:
        db = json.load(f)

    global_settings = db["global_settings"]
    db_modified = False
    is_weekly_discovery_day = datetime.datetime.utcnow().weekday() == 0  # Mondays

    for niche in db["niches"]:
        print(f"\n=== Processing {niche['niche_id']} ===")
        try:
            if is_weekly_discovery_day:
                if discover_new_tools(niche):
                    db_modified = True

            if ensure_situations(niche, global_settings):
                db_modified = True

            script_data, situation_id, compared_tools = generate_situational_script(niche, global_settings)
            work_dir = f"/tmp/{niche['niche_id']}"
            video_path = build_video(script_data, niche["voice_id"], work_dir)

            register_keyword_in_kv(
                niche["niche_id"],
                script_data["keyword"],
                compared_tools,
                script_data["rank_chart"]
            )
            upload_to_youtube(
                video_path,
                script_data,
                compared_tools,
                niche["yt_project"],
                niche["yt_secret_name"]
            )

            # Save memory so situation & keyword never repeat
            niche.setdefault("completed_situations", []).append(situation_id)
            niche.setdefault("used_keywords", []).append(script_data["keyword"])
            db_modified = True

            shutil.rmtree(work_dir, ignore_errors=True)
        except Exception as e:
            print(f"[Error in {niche['niche_id']}] {e}")

    if db_modified:
        with open(DB_PATH, "w", encoding="utf-8") as f:
            json.dump(db, f, indent=2)
        print("\n[DB Updated] Saved new memory state to products_db.json")

if __name__ == "__main__":
    run_pipeline()

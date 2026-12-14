import sys
import os
# Tambahkan root project ke sys.path agar import absolut berjalan
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import asyncio
import os
from tiktokautoreply.playwright_modular import open_browser_and_page, is_captcha_present, scroll_to_target_comment, auto_reply_on_comment
# Ganti dengan import DB dan AI service asli Anda
from db_utils import get_unreplied_comments_by_video, update_ai_answer, update_is_replied, update_captcha_status
def get_comments_to_reply(video_id):
    # Query DB untuk komentar yang belum dibalas (isReplied=0)
    rows = get_unreplied_comments_by_video(video_id)
    print("[DEBUG] Hasil raw get_unreplied_comments_by_video:", rows)
    # Pastikan hasilnya list of dict dengan minimal id dan text
    result = [
        {"id": row[1], "text": row[4]} if isinstance(row, (list, tuple)) else {"id": row["comment_id"], "text": row["text"]}
        for row in rows
    ]
    print("[DEBUG] Hasil mapping get_comments_to_reply:", result)
    return result
def save_answer_to_db(comment_id, answer):
    update_ai_answer(str(comment_id), answer)
def update_comment_status(comment_id, status):
    # status: 'success' (1), 'failed' (0), 'not_found' (0)
    is_replied = 1 if status == "success" else 0
    update_is_replied(str(comment_id), is_replied)
def update_user_captcha_status(user_id, status):
    # status: 'pending' ("true"), 'clear' ("false")
    captcha_status = "true" if status == "pending" else "false"
    update_captcha_status(user_id, captcha_status)
def notify_admin(msg):
    print(f"[ADMIN NOTIF] {msg}")
async def wait_for_admin_trigger():
    print("[WAIT] Menunggu admin trigger untuk lanjut...")
    while True:
        await asyncio.sleep(10)
        # Cek trigger dari admin, jika sudah, break
        # Contoh: if check_trigger_from_db(): break
        print("[WAIT] Masih menunggu admin...")
        break
async def generate_ai_answer(comment_text):
    import random
    default_responses = ["hello tiktok", "tiktok keren", "tiktok rame banget"]
    try:
        from google import genai
    except ImportError:
        print("[ERROR] google-generativeai belum terinstall. Jalankan: pip install google-generativeai")
        return random.choice(default_responses)
    try:
        api_key = os.getenv("GEMINI_API_KEY") or "AIzaSyBHimg4F7Hn3HQcPoQ9kyvOzXB0sbYP3YU"
        os.environ["GEMINI_API_KEY"] = api_key
        client = genai.Client()
        prompt = f"Buatkan balasan yang relevan dan sopan untuk komentar berikut:\n\n'{comment_text}' , langsung balasannya saja tanpa tambahan teks lain. Jawaban harus singkat, maksimal 200 char."
        response = client.models.generate_content(
            model="gemini-3-flash-preview",
            contents=prompt
        )
        return getattr(response, "text", str(response))
    except Exception as e:
        print(f"[ERROR] AI service error: {e}")
        return random.choice(default_responses)
async def auto_reply_batch(video_id, video_url, user_id):
    playwright, browser, context, page = await open_browser_and_page(video_url)
    try:
        if await is_captcha_present(page):
            update_user_captcha_status(user_id, "pending")
            notify_admin("Captcha muncul, silakan selesaikan manual.")
            await wait_for_admin_trigger()
        comments = get_comments_to_reply(video_id)
        for idx, comment in enumerate(comments):
            print(f"[DEBUG] Iterasi ke-{idx}, comment: {comment} (type: {type(comment)})")
            answer = await generate_ai_answer(comment["text"])
            save_answer_to_db(comment["id"], answer)
            el = await scroll_to_target_comment(page, str(comment["text"]))
            if not el:
                update_comment_status(comment["id"], "not_found")
                continue
            await asyncio.sleep(60)
            success = await auto_reply_on_comment(page, el, answer)
            update_comment_status(comment["id"], "success" if success else "failed")
            if await is_captcha_present(page):
                update_user_captcha_status(user_id, "pending")
                notify_admin("Captcha muncul di tengah proses.")
                await wait_for_admin_trigger()
    finally:
        await browser.close()
        await playwright.stop()

if __name__ == "__main__":
    # Contoh pemanggilan
    video_id = "7547974918852447504"
    video_url = "https://tiktok.com/@/video/7547974918852447504"
    user_id = 1
    asyncio.run(auto_reply_batch(video_id, video_url, user_id))

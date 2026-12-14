import asyncio
from playwright.async_api import async_playwright
import json
import os

# Fungsi untuk load cookies
async def load_cookies(context):
    cookies_path = os.path.join(os.path.dirname(__file__), "cookies", "tiktok_cookies.json")
    if os.path.exists(cookies_path):
        with open(cookies_path, "r", encoding="utf-8") as f:
            cookies = json.load(f)
        await context.add_cookies(cookies)
        print(f"[INFO] Cookies loaded: {len(cookies)} items.")
    else:
        print(f"[ERROR] File cookies tidak ditemukan: {cookies_path}")
        raise Exception("Cookies file not found")

# 1. Fungsi untuk membuka browser dan page
async def open_browser_and_page(video_url):
    playwright = await async_playwright().start()
    browser = await playwright.chromium.launch(headless=False)
    context = await browser.new_context(
        viewport={"width": 1280, "height": 800},
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    await load_cookies(context)
    page = await context.new_page()
    await page.goto(video_url)
    print(f"[INFO] Video sudah dibuka: {video_url}")
    await page.wait_for_timeout(5000)
    # Tutup popup keyboard shortcuts jika ada
    try:
        popups = await page.query_selector_all('div[class*="DivKeyboardShortcutContainer"]')
        for popup in popups:
            has_title = await popup.query_selector('div:has-text("Introducing keyboard shortcuts!")')
            if has_title:
                await popup.evaluate('el => el.remove()')
                print("[INFO] Popup keyboard shortcuts dihapus.")
                break
    except Exception as e:
        print(f"[WARNING] Gagal menghapus popup keyboard shortcuts: {e}")
    # Klik tombol comment
    try:
        await page.wait_for_selector('span[data-e2e="comment-icon"]', timeout=10000)
        comment_span = await page.query_selector('span[data-e2e="comment-icon"]')
        if comment_span:
            comment_button = await comment_span.evaluate_handle('el => el.closest("button")')
            if comment_button:
                await comment_button.click()
                print("[INFO] Button comment diklik.")
    except Exception as e:
        print(f"[WARNING] Gagal klik button comment: {e}")
    # Cek captcha
    if await is_captcha_present(page):
        print('[STOP] Captcha muncul, silakan selesaikan manual di browser!')
        return None
    return playwright, browser, context, page

# 2. Fungsi untuk mencari komentar dan scroll ke komentar target
async def scroll_to_target_comment(page, target_comment_text):
    # Cek captcha
    if await is_captcha_present(page):
        print('[STOP] Captcha muncul, silakan selesaikan manual di browser!')
        return None
    comments_selector = 'span[data-e2e^="comment-level-"] span.TUXText'
    comment_object_selector = 'div[class*="DivCommentObjectWrapper"]'
    try:
        await page.wait_for_selector(comments_selector, timeout=15000)
        print("[INFO] Komentar pertama sudah muncul, mulai scraping...")
    except Exception:
        print("[WARNING] Tidak menemukan komentar dalam 15 detik.")
        return None
    comment_objects = await page.query_selector_all(comment_object_selector)
    if not comment_objects:
        print("[WARNING] Tidak menemukan DivCommentObjectWrapper untuk scroll.")
        return None
    obj = comment_objects[0]
    box = await obj.bounding_box()
    if not box:
        print("[WARNING] Tidak bisa mendapatkan bounding box DivCommentObjectWrapper pertama.")
        return None
    x = box["x"] + box["width"] / 2
    y = box["y"] + box["height"] / 2
    await page.mouse.move(x, y)
    all_comments = set()
    no_new_count = 0
    max_no_new = 3
    import random
    i = 1
    while i <= 100:
        scroll_times = random.randint(1, 3)
        for _ in range(scroll_times):
            await obj.evaluate('(el) => { el.scrollTop = el.scrollHeight; }')
            await page.mouse.wheel(0, 2000)
            print(f"[DEBUG] Scroll ke-{i} pada DivCommentObjectWrapper pertama.")
            await page.wait_for_timeout(300)
            i += 1
        print(f"[STEP] Ambil komentar setelah {i-1} scroll...{target_comment_text}")
        comment_elements = await page.query_selector_all(comments_selector)
        new_found = False
        for el in comment_elements:
            text = await el.inner_text()
            if text not in all_comments:
                all_comments.add(text)
                new_found = True
            if text.strip() == target_comment_text.strip():
                print(f"[MATCH] Komentar target ditemukan: {text}")
                await el.scroll_into_view_if_needed()
                print(f"[ACTION] Scroll ke komentar target.")
                await page.wait_for_timeout(2000)
                return el
        if not new_found:
            no_new_count += 1
            print(f"[DEBUG] Tidak ada komentar baru. no_new_count={no_new_count}")
        else:
            no_new_count = 0
            print(f"[DEBUG] Komentar baru ditemukan. Reset no_new_count.")
        if no_new_count >= max_no_new:
            print(f"[INFO] Sudah 3 kali berturut-turut tidak ada komentar baru. Stop scroll.")
            break
    print("[WARNING] Komentar target tidak ditemukan setelah scroll maksimal.")
    return None

# 3. Fungsi auto reply pada target komentar
async def auto_reply_on_comment(page, comment_element, reply_text):
    # Cek captcha
    if await is_captcha_present(page):
        print('[STOP] Captcha muncul, silakan selesaikan manual di browser!')
        return False
    parent_comment = await comment_element.evaluate_handle('el => el.closest("div[class*=DivCommentObjectWrapper]")')
    if not parent_comment:
        print("[WARNING] Parent comment tidak ditemukan.")
        return False
    reply_btn = await parent_comment.query_selector('p[data-e2e^="comment-reply-"]')
    if not reply_btn:
        print("[WARNING] Tombol reply tidak ditemukan.")
        return False
    await reply_btn.click()
    print("[ACTION] Button Reply diklik.")
    await page.wait_for_timeout(1000)
    # Ketik balasan
    import random
    for char in reply_text:
        await page.keyboard.type(char, delay=random.randint(180, 500))
    print(f"[ACTION] Balasan diketik: {reply_text}")
    await page.wait_for_timeout(1000)
    # Klik tombol post
    post_btn = await parent_comment.query_selector('button[data-e2e="comment-post"]')
    if not post_btn:
        btns = await parent_comment.query_selector_all('button')
        for b in btns:
            try:
                text = await b.inner_text()
                if text.strip().lower() == "post":
                    post_btn = b
                    break
            except Exception:
                continue
    if not post_btn:
        print('Tombol post tidak ditemukan di parent_comment')
        return False
    await post_btn.click()
    print(f"[ACTION] Tombol post diklik.")
    return True


# Mengecek apakah captcha TikTok muncul di halaman
async def is_captcha_present(page):
    try:
        el = await page.query_selector('div#tiktok-verify-ele')
        if el:
            display = await el.get_attribute('style')
            # Jika display: none, captcha TIDAK muncul
            if display is not None and 'display: none' in display:
                print('[INFO] Captcha element ditemukan, tapi tidak aktif.')
                return False
            else:
                print('[WARNING] Captcha terdeteksi!')
                return True
        else:
            print('[INFO] Captcha element tidak ditemukan.')
            return False
    except Exception as e:
        print(f'[ERROR] Gagal mendeteksi captcha: {e}')
        return False


# Contoh pemakaian
async def main(video_url, target_comment_text, reply_text):
    playwright, browser, context, page = await open_browser_and_page(video_url)
    comment_element = await scroll_to_target_comment(page, target_comment_text)
    if comment_element:
        await auto_reply_on_comment(page, comment_element, reply_text)
    print("[INFO] Tekan ENTER di terminal untuk menutup browser...")
    await asyncio.get_event_loop().run_in_executor(None, input, "[PROMPT] Tekan ENTER untuk keluar...")
    await browser.close()
    await playwright.stop()

if __name__ == "__main__":
    import sys
    video_url = "https://www.tiktok.com/@hobbyunboxing07/video/7426170352402779397"
    if len(sys.argv) > 1:
        video_url = sys.argv[1]

    async def interactive():
        playwright, browser, context, page = await open_browser_and_page(video_url)
        while True:
            cmd = input("Perintah (scroll/reply/exit): ").strip().lower()
            if cmd == "scroll":
                target_comment = input("Komentar target: ")
                await scroll_to_target_comment(page, target_comment)
            elif cmd == "reply":
                target_comment = input("Komentar target: ")
                reply_text = input("Balasan: ")
                el = await scroll_to_target_comment(page, target_comment)
                if el:
                    await auto_reply_on_comment(page, el, reply_text)
            elif cmd == "exit":
                break
            else:
                print("Perintah tidak dikenali. Pilih: scroll, reply, exit")
        await browser.close()
        await playwright.stop()

    asyncio.run(interactive())

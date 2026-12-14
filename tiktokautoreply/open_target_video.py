import asyncio
from playwright.async_api import async_playwright
import json
import os

# Fungsi untuk membuka video dan klik tombol comment saja
def get_cookies():
    cookies_path = os.path.join(os.path.dirname(__file__), "cookies", "tiktok_cookies.json")
    cookies = []
    if os.path.exists(cookies_path):
        with open(cookies_path, "r", encoding="utf-8") as f:
            cookies = json.load(f)
        print(f"[INFO] Cookies loaded: {len(cookies)} items.")
    else:
        print(f"[ERROR] File cookies tidak ditemukan: {cookies_path}")
        return None
    return cookies

async def open_target_video(video_url):
    print("[STEP 1] Load cookies...")
    cookies = get_cookies()
    if cookies is None:
        return
    print("[STEP 2] Launching Playwright and browser in DESKTOP (web) mode...")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        print("[STEP 3] Set cookies ke context...")
        await context.add_cookies(cookies)
        print(f"[STEP 4] Buka video: {video_url}")
        await page.goto(video_url)
        print("[INFO] Video sudah dibuka. Browser tetap terbuka untuk debug manual.")
        await page.wait_for_timeout(5000)
        # Tutup popup 'Introducing keyboard shortcuts!' jika muncul
        try:
            print("[STEP] Cek dan hapus popup 'Introducing keyboard shortcuts!' (selector spesifik)...")
            popups = await page.query_selector_all('div[class*="DivKeyboardShortcutContainer"]')
            found = False
            for popup in popups:
                has_title = await popup.query_selector('div:has-text("Introducing keyboard shortcuts!")')
                if has_title:
                    await popup.evaluate('el => el.remove()')
                    print("[INFO] Popup keyboard shortcuts berhasil dihapus dari DOM.")
                    found = True
                    break
            if not found:
                print("[INFO] Popup keyboard shortcuts tidak ditemukan.")
        except Exception as e:
            print(f"[WARNING] Gagal menghapus popup keyboard shortcuts: {e}")
        # Step: Klik button comment
        try:
            print("[STEP] Cari dan klik button comment...")
            await page.wait_for_selector('span[data-e2e="comment-icon"]', timeout=10000)
            comment_span = await page.query_selector('span[data-e2e="comment-icon"]')
            if comment_span:
                comment_button = await comment_span.evaluate_handle('el => el.closest("button")')
                if comment_button:
                    await comment_button.click()
                    print("[INFO] Button comment berhasil diklik.")
                else:
                    print("[WARNING] Button parent dari span comment-icon tidak ditemukan.")
            else:
                print("[WARNING] Span comment-icon tidak ditemukan.")
        except Exception as e:
            print(f"[WARNING] Gagal klik button comment: {e}")
        print("[INFO] Tekan ENTER di terminal untuk menutup browser...")
        await asyncio.get_event_loop().run_in_executor(None, input, "[PROMPT] Tekan ENTER untuk keluar...")

if __name__ == "__main__":
    import sys
    video_url = "https://www.tiktok.com/@hobbyunboxing07/video/7426170352402779397"
    if len(sys.argv) > 1:
        video_url = sys.argv[1]
    asyncio.run(open_target_video(video_url))

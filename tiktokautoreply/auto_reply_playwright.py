import asyncio
from playwright.async_api import async_playwright
import time
import logging
import json
import os


async def auto_reply_tiktok(video_url, target_comment_text, reply_text):
    print("[STEP 1] Load cookies...")
    cookies_path = os.path.join(os.path.dirname(__file__), "cookies", "tiktok_cookies.json")
    cookies = []
    if os.path.exists(cookies_path):
        with open(cookies_path, "r", encoding="utf-8") as f:
            cookies = json.load(f)
        print(f"[INFO] Cookies loaded: {len(cookies)} items.")
    else:
        print(f"[ERROR] File cookies tidak ditemukan: {cookies_path}")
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
        # Tambahkan jeda agar modal sempat muncul
        await page.wait_for_timeout(5000)
        # Tutup popup 'Introducing keyboard shortcuts!' jika muncul
        try:
            print("[STEP] Cek dan hapus popup 'Introducing keyboard shortcuts!' (selector spesifik)...")
            # Cari semua elemen dengan class yang mengandung 'DivKeyboardShortcutContainer'
            popups = await page.query_selector_all('div[class*="DivKeyboardShortcutContainer"]')
            found = False
            for popup in popups:
                # Pastikan popup mengandung judul 'Introducing keyboard shortcuts!'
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
            # Tunggu hingga span comment-icon muncul
            await page.wait_for_selector('span[data-e2e="comment-icon"]', timeout=10000)
            # Cari parent button dari span tersebut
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
        # Tahan proses agar browser tidak langsung close

        # Step: Scrap and scroll comments
        print("[STEP] Mulai scraping komentar dan scroll...")
        # Selector baru sesuai struktur HTML
        comments_selector = 'span[data-e2e^="comment-level-"] span.TUXText'
        comment_section_selector = 'div[class*="DivCommentListContainer"]'  # Main comment section
        # Tunggu hingga komentar pertama muncul
        try:
            await page.wait_for_selector(comments_selector, timeout=15000)
            print("[INFO] Komentar pertama sudah muncul, mulai scraping...")
        except Exception:
            print("[WARNING] Tidak menemukan komentar dalam 15 detik, scraping dibatalkan.")
            await asyncio.get_event_loop().run_in_executor(None, input, "[PROMPT] Tekan ENTER untuk keluar...")
            return
        # Step 1: Scroll 20 kali di setiap DivCommentObjectWrapper
        comment_object_selector = 'div[class*="DivCommentObjectWrapper"]'
        comment_objects = await page.query_selector_all(comment_object_selector)
        if comment_objects:
            print(f"[STEP] Melakukan scroll sebanyak 100 kali pada DivCommentObjectWrapper pertama...")
            obj = comment_objects[0]
            box = await obj.bounding_box()
            if box:
                x = box["x"] + box["width"] / 2
                y = box["y"] + box["height"] / 2
                await page.mouse.move(x, y)
                all_comments = set()
                no_new_count = 0
                max_no_new = 3
                for i in range(1, 101):
                    await obj.evaluate('(el) => { el.scrollTop = el.scrollHeight; }')
                    await page.mouse.wheel(0, 2000)
                    print(f"[DEBUG] Scroll ke-{i} pada DivCommentObjectWrapper pertama.")
                    await page.wait_for_timeout(300)
                    if i % 3 == 0:
                        print(f"[STEP] Ambil komentar setelah {i} scroll...")
                        comment_elements = await page.query_selector_all(comments_selector)
                        new_found = False
                        found_target = False
                        for el in comment_elements:
                            text = await el.inner_text()
                            print(f"[SCRAP] Komentar: {text}")
                            if text not in all_comments:
                                all_comments.add(text)
                                new_found = True
                            if text.strip() == target_comment_text.strip():
                                print(f"[MATCH] Komentar target ditemukan: {text}")
                                # Scroll ke komentar target
                                await el.scroll_into_view_if_needed()
                                print(f"[ACTION] Scroll ke komentar target.")
                                await page.wait_for_timeout(30000)  # Delay 5 detik sebelum klik Reply
                                # Cari button Reply di parent comment
                                parent_comment = await el.evaluate_handle('el => el.closest("div[class*=DivCommentObjectWrapper]")')
                                if parent_comment:
                                    reply_btn = await parent_comment.query_selector('p[data-e2e^="comment-reply-"]')
                                    if reply_btn:
                                        await reply_btn.click()
                                        print(f"[ACTION] Button Reply diklik pada komentar: {text}")
                                        # Fokus hanya pada reply box dan tombol post di parent_comment
                                        success = False
                                        try:
                                            # Setelah klik Reply, tunggu sebentar agar fokus benar di reply box
                                            await page.wait_for_timeout(15000)
                                            # Ketik balasan dengan delay random per karakter (180-300ms) agar lebih human-like
                                            import random
                                            for char in reply_text:
                                                await page.keyboard.type(char, delay=random.randint(180, 300))
                                            print(f"[ACTION] Balasan diketik via keyboard.type (delay random 180-300ms) di elemen yang sudah fokus: {reply_text}")
                                            # Delay sebelum klik tombol Post
                                            await page.wait_for_timeout(5000)
                                            # Cari tombol post di parent_comment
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
                                                raise Exception('Tombol post tidak ditemukan di parent_comment')
                                            await post_btn.click()
                                            print(f"[ACTION] Tombol post diklik secara natural di parent_comment.")
                                            success = True
                                        except Exception as e:
                                            print(f"[ERROR] Gagal mengetik/kirim balasan secara human-like di reply box parent_comment: {e}")
                                else:
                                    print(f"[WARNING] Parent comment tidak ditemukan untuk komentar: {text}")
                                found_target = True
                                break
                        if found_target:
                            print(f"[STOP] Proses scroll dan scrap dihentikan karena komentar target ditemukan.")
                            break
                        if not new_found:
                            no_new_count += 1
                            print(f"[DEBUG] Tidak ada komentar baru. no_new_count={no_new_count}")
                        else:
                            no_new_count = 0
                            print(f"[DEBUG] Komentar baru ditemukan. Reset no_new_count.")
                        if no_new_count >= max_no_new:
                            print(f"[INFO] Sudah 3 kali berturut-turut tidak ada komentar baru. Stop scroll.")
                            break
            else:
                print(f"[WARNING] Tidak bisa mendapatkan bounding box DivCommentObjectWrapper pertama.")
        else:
            print("[WARNING] Tidak menemukan DivCommentObjectWrapper untuk scroll.")
        print(f"[STEP] Scroll selesai. Mulai simpan komentar...")
        print(f"[RESULT] Total komentar terambil: {len(all_comments)}")
        # Optional: simpan ke file
        with open("scraped_comments.txt", "w", encoding="utf-8") as f:
            for comment in all_comments:
                f.write(comment + "\n")
        print("[INFO] Komentar sudah disimpan ke scraped_comments.txt")
        await asyncio.get_event_loop().run_in_executor(None, input, "[PROMPT] Tekan ENTER untuk keluar...")

if __name__ == "__main__":
    video_url = "https://www.tiktok.com/@hobbyunboxing07/video/7426170352402779397"
    target_comment_text = "gw dapat emas 1gram"
    reply_text = "wow keren banget, selamat ya!"
    asyncio.run(auto_reply_tiktok(video_url, target_comment_text, reply_text))

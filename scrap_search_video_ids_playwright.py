
import asyncio
import json
import os
import click
import time
import random
from pathlib import Path
from urllib.parse import quote, urlsplit
from playwright.async_api import async_playwright


def load_tiktok_cookies():
    path = Path(__file__).resolve().with_name("tiktok_cookies.local.json")
    if not path.is_file():
        return []

    try:
        cookies = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError("tiktok_cookies.local.json must contain a JSON cookie array") from exc

    if not isinstance(cookies, list):
        raise ValueError("tiktok_cookies.local.json must contain a JSON cookie array")

    playwright_cookies = []
    allowed_fields = {
        "name", "value", "domain", "path", "expires",
        "httpOnly", "secure", "sameSite", "url",
    }
    same_site_values = {
        "strict": "Strict",
        "lax": "Lax",
        "none": "None",
        "no_restriction": "None",
    }

    for cookie in cookies:
        if not isinstance(cookie, dict) or not cookie.get("name") or "value" not in cookie:
            raise ValueError("Cookie entries must include name and value")

        normalized = {
            key: value
            for key, value in cookie.items()
            if key in allowed_fields
        }
        expiry = cookie.get("expires", cookie.get("expiry", cookie.get("expirationDate")))
        if expiry and float(expiry) > 0:
            normalized["expires"] = float(expiry)
        else:
            normalized.pop("expires", None)

        same_site = cookie.get("sameSite")
        if same_site:
            normalized["sameSite"] = same_site_values.get(
                str(same_site).lower(),
                same_site if same_site in ("Strict", "Lax", "None") else None,
            )
            if normalized["sameSite"] is None:
                normalized.pop("sameSite")

        if not normalized.get("url") and not (
            normalized.get("domain") and normalized.get("path")
        ):
            raise ValueError("Cookie entries must include url or domain and path")
        host = normalized.get("domain", "").lstrip(".").lower()
        if not host and normalized.get("url"):
            host = (urlsplit(normalized["url"]).hostname or "").lower()
        if host != "tiktok.com" and not host.endswith(".tiktok.com"):
            continue
        playwright_cookies.append(normalized)

    if cookies and not playwright_cookies:
        raise ValueError("No TikTok-domain cookies found in tiktok_cookies.local.json")
    return playwright_cookies


async def collect_video_ids(keyword, scroll_count, max_results):
    """Collect video IDs for a search term without writing an output file."""
    video_ids = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        try:
            cookies = load_tiktok_cookies()
            if cookies:
                await context.add_cookies(cookies)
            page = await context.new_page()
            search_url = (
                f"https://www.tiktok.com/search/video?q={quote(keyword)}"
                f"&t={int(time.time() * 1000)}"
            )

            print(f"url : '{search_url}'")
            await page.goto(search_url, wait_until='domcontentloaded')
            await page.wait_for_timeout(random.randint(3000, 6000))
            # await page.reload(wait_until='domcontentloaded')
            # await page.wait_for_timeout(random.randint(3000, 6000))
            for i in range(scroll_count):
                links = await page.query_selector_all('a[href*="/video/"]')
                print(f"Scroll {i+1}/{scroll_count}: Ditemukan {len(links)} link video.")
                for link in links:
                    href = await link.get_attribute('href')
                    if href and '/video/' in href:
                        vid = href.split('/video/')[-1].split('?')[0]
                        if vid not in video_ids:
                            video_ids.append(vid)
                    if len(video_ids) >= max_results:
                        break
                if len(video_ids) >= max_results:
                    break
                await page.evaluate('window.scrollBy(0, window.innerHeight)')
                await page.wait_for_timeout(2000)
        finally:
            await context.close()
            await browser.close()
    return video_ids


@click.command()
@click.argument('keyword')
@click.option('--output', default='data', help='Folder output hasil video id')
@click.option('--scroll', 'scroll_count', default=5, help='Jumlah scroll (semakin banyak semakin banyak video)')
@click.option('--max', 'max_results', default=50, help='Jumlah maksimal video id yang diambil')
def scrap_search_video_ids_playwright(keyword, output, scroll_count, max_results):
    """
    Scrap video id dari hasil search TikTok menggunakan Playwright (scroll seperti FYP).
    """
    async def run():
        video_ids = await collect_video_ids(keyword, scroll_count, max_results)
        os.makedirs(output, exist_ok=True)
        out_path = os.path.join(output, f'search_{keyword}_video_ids.json')
        with open(out_path, 'w', encoding='utf-8') as f:
            json.dump(video_ids, f, ensure_ascii=False, indent=2)
        print(f"Berhasil scrap {len(video_ids)} video id. Disimpan di {out_path}")
    asyncio.run(run())

if __name__ == '__main__':
    scrap_search_video_ids_playwright()

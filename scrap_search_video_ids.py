import requests
import click
import json
import os
from urllib.parse import quote

@click.command()
@click.argument('keyword')
@click.option('--output', default='data', help='Folder output hasil video id')
@click.option('--max', 'max_results', default=50, help='Jumlah maksimal video id yang diambil')
def scrap_search_video_ids(keyword, output, max_results):
    """
    Scrap video id dari hasil search TikTok berdasarkan KEYWORD.
    """
    print(f"Scrapping video id dari hasil search TikTok: '{keyword}' ...")
    url = f"https://www.tiktok.com/api/search/general/full/?keyword={quote(keyword)}&count={max_results}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://www.tiktok.com/",
        "Accept": "application/json, text/plain, */*"
    }
    resp = requests.get(url, headers=headers)
    resp.raise_for_status()
    try:
        data = resp.json()
    except Exception:
        print('Gagal decode JSON. Response mentah:')
        print(resp.text[:1000])
        return
    video_ids = []
    for item in data.get('data', []):
        if item.get('type') == 1 and 'aweme_info' in item:
            video_id = item['aweme_info'].get('aweme_id')
            if video_id:
                video_ids.append(video_id)
        elif 'aweme_id' in item:
            video_ids.append(item['aweme_id'])
    # Simpan hasil
    os.makedirs(output, exist_ok=True)
    out_path = os.path.join(output, f'search_{keyword}_video_ids.json')
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(video_ids, f, ensure_ascii=False, indent=2)
    print(f"Berhasil scrap {len(video_ids)} video id. Disimpan di {out_path}")

if __name__ == '__main__':
    scrap_search_video_ids()

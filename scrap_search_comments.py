import json
import os
from tiktokcomment import TiktokComment
from tiktokcomment.typing import Comments
from loguru import logger
from sentiment_utils import add_sentiment_recursive

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Scrap comments dari hasil search video TikTok.")
    parser.add_argument('--keyword', required=True, help='Keyword pencarian video TikTok')
    parser.add_argument('--max', type=int, default=20, help='Jumlah maksimal video id yang diambil dari hasil search')
    parser.add_argument('--output', default='data', help='Folder output hasil')
    args = parser.parse_args()

    # Path hasil search video id
    search_path = os.path.join(args.output, f'search_{args.keyword}_video_ids.json')
    if not os.path.exists(search_path):
        logger.error(f"File video id hasil search tidak ditemukan: {search_path}")
        return
    with open(search_path, 'r', encoding='utf-8') as f:
        video_ids = json.load(f)
    if not video_ids:
        logger.error("Tidak ada video ID di hasil search.")
        return
    video_ids = video_ids[:args.max]

    output_dir = args.output
    if not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)

    for vid in video_ids:
        logger.info(f"Scraping comments for video ID: {vid}")
        try:
            comments: Comments = TiktokComment()(aweme_id=vid)
            comments_data = dict(comments.dict)
            if 'comments' in comments_data and isinstance(comments_data['comments'], list):
                comments_data['comments'] = [add_sentiment_recursive(c) for c in comments_data['comments']]
            out_path = os.path.join(output_dir, f"{vid}.json")
            with open(out_path, 'w', encoding='utf-8') as fout:
                json.dump(comments_data, fout, ensure_ascii=False, indent=4)
            logger.info(f"Saved comments to {out_path}")
        except Exception as e:
            logger.error(f"Gagal scrap comments untuk {vid}: {e}")

if __name__ == "__main__":
    main()

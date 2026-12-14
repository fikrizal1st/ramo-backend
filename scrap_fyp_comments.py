
import json
import os
from tiktokcomment import TiktokComment
from tiktokcomment.typing import Comments
from loguru import logger
from sentiment_utils import add_sentiment_recursive


def filter_comments_by_keywords(comments, keywords):
    def has_keyword(text):
        text_lower = text.lower()
        return any(kw in text_lower for kw in keywords)
    def filter_comment(comment):
        if has_keyword(comment.get('comment', '')):
            return comment
        replies = comment.get('replies', [])
        matched_replies = [r for r in (filter_comment(r) for r in replies) if r]
        if matched_replies:
            new_comment = dict(comment)
            new_comment['replies'] = matched_replies
            new_comment['total_reply'] = len(matched_replies)
            return new_comment
        return None
    return [c for c in (filter_comment(c) for c in comments) if c]

def main():
    import argparse

    parser = argparse.ArgumentParser(description="Scrap comments dari video FYP TikTok.")
    parser.add_argument('--keywords', nargs='*', help='List keyword untuk filter (opsional)')
    parser.add_argument('--size', type=int, default=None, help='Jumlah video_id yang akan di-scrap (opsional, default: semua)')
    args = parser.parse_args()

    # Load video IDs dari file
    with open('data/fyp_video_ids.json', 'r', encoding='utf-8') as f:
        video_ids = json.load(f)
    if not video_ids:
        logger.error("Tidak ada video ID di data/fyp_video_ids.json")
        return

    # Batasi jumlah video_id jika --size diberikan
    if args.size is not None:
        video_ids = video_ids[:args.size]

    output_dir = "data"
    if not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)

    for vid in video_ids:
        logger.info(f"Scraping comments for video ID: {vid}")
        try:
            comments: Comments = TiktokComment()(aweme_id=vid)
            # Tambahkan sentimen ke seluruh komentar sebelum simpan
            comments_data = dict(comments.dict)
            if 'comments' in comments_data and isinstance(comments_data['comments'], list):
                comments_data['comments'] = [add_sentiment_recursive(c) for c in comments_data['comments']]
            out_path = os.path.join(output_dir, f"{vid}.json")
            with open(out_path, 'w', encoding='utf-8') as fout:
                json.dump(comments_data, fout, ensure_ascii=False, indent=4)
            logger.info(f"Saved comments to {out_path}")

            # Jika ada keywords, filter dan simpan hasilnya
            if args.keywords:
                keywords = [kw.lower() for kw in args.keywords]
                filtered = filter_comments_by_keywords(comments_data.get('comments', []), keywords)
                output_data = dict(comments_data)
                output_data['comments'] = filtered
                output_data['matched_count'] = len(filtered)
                out_path_kw = os.path.join(output_dir, f"{vid}_keyword.json")
                with open(out_path_kw, 'w', encoding='utf-8') as fout:
                    json.dump(output_data, fout, ensure_ascii=False, indent=4)
                logger.info(f"Saved filtered comments to {out_path_kw}")
        except Exception as e:
            logger.error(f"Gagal scrap comments untuk {vid}: {e}")

if __name__ == "__main__":
    main()

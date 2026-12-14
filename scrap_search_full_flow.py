import os
import json
import re
from loguru import logger
from tiktokcomment import TiktokComment
from tiktokcomment.typing import Comments

from sentiment_utils import add_sentiment_recursive
from scrap_search_video_ids_playwright import scrap_search_video_ids_playwright
from db_utils import insert_video_and_comments
from tiktokcomment.video_metadata import fetch_video_like_count

def extract_video_id_from_url(video_url):
    """Extract video ID dari TikTok URL"""
    if not video_url:
        return None
    # Cari pattern /video/{id}/ atau /video/{id}?
    match = re.search(r'/video/(\d+)', video_url)
    if match:
        return match.group(1)
    return None

def create_converted_url(video_id):
    """Create simplified TikTok video URL dari video ID"""
    if not video_id:
        return None
    return f"https://tiktok.com/@/video/{video_id}"

def filter_comments_by_keywords(comments, keywords):
    def has_keyword(text):
        text_lower = text.lower()
        result = any(kw in text_lower for kw in keywords)
        logger.debug(f"[DEBUG] Checking: '{text_lower}' | Keywords: {keywords} | Result: {result}")
        return result
    def filter_comment(comment):
        # Cek field 'text' (atau fallback ke 'comment')
        comment_text = comment.get('text') or comment.get('comment', '')
        if has_keyword(comment_text):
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
    parser = argparse.ArgumentParser(description="Gabungkan scrap search video id, scrap comment, sentimen, dan filter keywords (opsional)")
    parser.add_argument('--search', required=True, nargs='+', help='Kata kunci pencarian video TikTok (bisa multiple kata, contoh: --search hp samsung)')
    parser.add_argument('--max', type=int, default=20, help='Jumlah maksimal video id yang diambil dari hasil search')
    parser.add_argument('--output', default='data', help='Folder output hasil')
    parser.add_argument('--scroll', type=int, default=5, help='Jumlah scroll untuk search')
    parser.add_argument('--keywords', nargs='*', help='(Opsional) filter komentar yang mengandung keyword (bisa multiple, contoh: --keywords bagus sempurna)')
    args = parser.parse_args()

    # Join search terms menjadi satu string untuk digunakan
    search_query = ' '.join(args.search)
    search_query_filename = '_'.join(args.search)  # Untuk filename

    # Pastikan keywords selalu satu kata per item
    if args.keywords:
        # Flatten dan split jika ada spasi di setiap keyword
        args.keywords = [kw for k in args.keywords for kw in k.split()]

    # 1. Scrap video id dari search
    logger.info(f"Scraping video id dari search: {search_query}")
    scrap_search_video_ids_playwright.callback(search_query, args.output, args.scroll, args.max)
    search_path = os.path.join(args.output, f'search_{search_query_filename}_video_ids.json')
    if not os.path.exists(search_path):
        logger.error(f"File video id hasil search tidak ditemukan: {search_path}")
        return
    with open(search_path, 'r', encoding='utf-8') as f:
        video_ids = json.load(f)
    if not video_ids:
        logger.error("Tidak ada video ID di hasil search.")
        return
    video_ids = video_ids[:args.max]

    # 2. Scrap comment tiap video id + sentimen + simpan raw + insert ke DB
    for vid in video_ids:
        logger.info(f"Scraping comments for video ID: {vid}")
        try:
            comments: Comments = TiktokComment()(aweme_id=vid)
            comments_data = dict(comments.dict)
            
            # Validasi data dari API
            if not comments_data:
                logger.warning(f"Empty response dari TiktokComment API untuk video {vid}, skip...")
                continue
            
            if 'comments' not in comments_data or not isinstance(comments_data.get('comments'), list):
                logger.warning(f"No comments field atau comments bukan list untuk video {vid}, skip...")
                continue
            
            # Add sentiment ke comments
            comments_data['comments'] = [add_sentiment_recursive(c) for c in comments_data['comments']]

            video_data = {
                "video_id": vid,
                "caption": comments_data.get("caption"),
                "video_url": comments_data.get("video_url"),
                "total_like": fetch_video_like_count(vid),
                "search": search_query,
                "keywords": args.keywords if args.keywords else [],
                "total_comment": len(comments_data.get("comments", [])),
                "total_filtered_comment": None
            }
            comments_data["total_like"] = video_data["total_like"]

            # Print log data yang akan disimpan
            comment_ids_scrapped = [c.get('comment_id') for c in comments_data.get('comments', [])]
            logger.info(f"Total comments scrapped: {len(comment_ids_scrapped)} | comment_ids: {comment_ids_scrapped}")

            # Tambahkan total_comments, video_id, converted_video_url, search_video, dan keywords ke raw data
            comments_data['total_comments'] = len(comment_ids_scrapped)
            comments_data['search_video'] = search_query
            comments_data['keywords'] = args.keywords if args.keywords else []
            extracted_video_id = extract_video_id_from_url(comments_data.get('video_url'))
            if extracted_video_id:
                comments_data['video_id'] = extracted_video_id
                comments_data['converted_video_url'] = create_converted_url(extracted_video_id)
            out_path = os.path.join(args.output, f"{vid}.json")
            with open(out_path, 'w', encoding='utf-8') as fout:
                json.dump(comments_data, fout, ensure_ascii=False, indent=4)
            logger.info(f"Saved raw comments to {out_path}")

            # Jika ada keywords, filter dan simpan hasil filter ke JSON (dan hanya simpan hasil filter ke DB)
            if args.keywords:
                keywords = [kw.lower() for kw in args.keywords]
                logger.info(f"[DEBUG] Akan memanggil filter_comments_by_keywords dengan keywords: {keywords}")
                filtered = filter_comments_by_keywords(comments_data.get('comments', []), keywords)
                logger.info(f"[DEBUG] Hasil filter_comments_by_keywords: {len(filtered)} komentar terfilter")
                output_data = dict(comments_data)
                output_data['comments'] = filtered
                output_data['matched_count'] = len(filtered)
                output_data['total_comments'] = len(filtered)
                output_data['search_video'] = search_query
                output_data['keywords'] = args.keywords if args.keywords else []
                # Pastikan video_id dan converted_video_url ada di output filtered juga
                extracted_video_id = extract_video_id_from_url(output_data.get('video_url'))
                if extracted_video_id and 'video_id' not in output_data:
                    output_data['video_id'] = extracted_video_id
                    output_data['converted_video_url'] = create_converted_url(extracted_video_id)
                out_path_kw = os.path.join(args.output, f"{vid}_keyword.json")
                with open(out_path_kw, 'w', encoding='utf-8') as fout:
                    json.dump(output_data, fout, ensure_ascii=False, indent=4)
                logger.info(f"Saved filtered comments to {out_path_kw}")
                # Log filtered comments
                filtered_ids = [c.get('comment_id') for c in filtered]
                logger.info(f"Filtered comments: {len(filtered_ids)} | comment_ids: {filtered_ids}")
                # Update video_data dengan total_filtered_comment
                video_data['total_filtered_comment'] = len(filtered)
                logger.info(f"Insert FILTERED comments to DB: {len(filtered_ids)} | comment_ids: {filtered_ids}")
                insert_video_and_comments(video_data, filtered)
            else:
                # Jika tidak ada keywords, hanya simpan video, dan set total_filtered_comment ke 0 jika tidak ada komentar
                total_comments = len(comments_data.get('comments', []))
                video_data['total_filtered_comment'] = total_comments
                if total_comments > 0:
                    logger.info(f"Insert all comments to DB: {len(comment_ids_scrapped)} | comment_ids: {comment_ids_scrapped}")
                    insert_video_and_comments(video_data, comments_data.get("comments", []))
                else:
                    logger.info(f"No comments to insert for video {vid}, only saving video metadata.")
                    insert_video_and_comments(video_data, [])

        except Exception as e:
            logger.error(f"Gagal scrap comments untuk {vid}: {type(e).__name__}: {e}")
            logger.warning(f"Skipping video {vid} due to error, continuing with next video...")
            continue

if __name__ == "__main__":
    main()

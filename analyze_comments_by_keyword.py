
import json
import os
from typing import List, Dict, Any
from loguru import logger
from sentiment_analyzer import analyze_sentiment


def add_sentiment_recursive(comment: Dict[str, Any]) -> Dict[str, Any]:
    # Tambahkan hasil sentimen pada comment utama dan seluruh reply secara rekursif
    comment = dict(comment)
    comment_text = comment.get('comment', '')
    comment['sentiment'] = analyze_sentiment(comment_text)
    if 'replies' in comment and isinstance(comment['replies'], list):
        comment['replies'] = [add_sentiment_recursive(r) for r in comment['replies']]
    return comment

def filter_comments_by_keywords(comments: List[Dict[str, Any]], keywords: List[str]) -> List[Dict[str, Any]]:
    """
    Filter comments dan replies berdasarkan keywords.
    Jika keyword ditemukan di reply, parent comment tetap ikut disimpan (beserta replies yang match saja).
    """
    def has_keyword(text: str) -> bool:
        text_lower = text.lower()
        return any(kw in text_lower for kw in keywords)

    def filter_comment(comment: Dict[str, Any]) -> Any:
        # Cek di comment utama
        if has_keyword(comment.get('comment', '')):
            return comment
        # Cek di replies
        replies = comment.get('replies', [])
        matched_replies = [r for r in (filter_comment(r) for r in replies) if r]
        if matched_replies:
            # Copy parent, hanya replies yang match
            new_comment = dict(comment)
            new_comment['replies'] = matched_replies
            new_comment['total_reply'] = len(matched_replies)
            return new_comment
        return None

    return [c for c in (filter_comment(c) for c in comments) if c]

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Analisa keyword pada file comment TikTok")
    parser.add_argument('--input', type=str, required=True, help='Path file comment (json)')
    parser.add_argument('--output', type=str, required=True, help='Path file output hasil analisa (json)')
    parser.add_argument('--keywords', nargs='+', required=True, help='List keyword (pisahkan dengan spasi)')
    args = parser.parse_args()

    with open(args.input, 'r', encoding='utf-8') as f:
        data = json.load(f)
    comments = data.get('comments', [])
    keywords = [kw.lower() for kw in args.keywords]

    # Tambahkan sentimen ke seluruh data sebelum filter
    comments_with_sentiment = [add_sentiment_recursive(c) for c in comments]

    logger.info(f"Analisa keyword: {keywords} pada {args.input}")
    filtered = filter_comments_by_keywords(comments_with_sentiment, keywords)

    # Simpan hasil ke file baru
    output_data = dict(data)
    output_data['comments'] = filtered
    output_data['matched_count'] = len(filtered)
    with open(args.output, 'w', encoding='utf-8') as fout:
        json.dump(output_data, fout, ensure_ascii=False, indent=4)
    logger.info(f"Hasil analisa disimpan ke {args.output}")

if __name__ == "__main__":
    main()

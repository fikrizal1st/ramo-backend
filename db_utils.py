


import json
import psycopg2
from psycopg2.extras import execute_batch

DB_CONN_STR = "postgres://hellomarket:hellomarketpassword@104.248.98.169:5432/tiktokscrapper"

def get_connection():
    return psycopg2.connect(DB_CONN_STR)

# Alias untuk konsistensi import di api.py
get_db_conn = get_connection

def flatten_comments_with_replies(comments, parent_id=None):
    """Flatten comments dan replies menjadi satu list dengan parent_id"""
    flattened = []
    for c in comments:
        c_copy = dict(c)
        c_copy['parent_id'] = parent_id
        c_copy['replies'] = []  # Remove replies dari dict
        flattened.append(c_copy)
        
        # Proses replies jika ada
        if c.get('replies') and isinstance(c.get('replies'), list):
            flattened.extend(flatten_comments_with_replies(c.get('replies'), c.get('comment_id')))
    
    return flattened

def insert_video_and_comments(video_data, comments):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                # Insert video dengan caption dan video_url
                cur.execute(
                    """
                    INSERT INTO videos (video_id, caption, video_url, search, keywords, total_comment, total_filtered_comment, total_like) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (video_id) DO UPDATE SET
                        caption = EXCLUDED.caption,
                        video_url = EXCLUDED.video_url,
                        search = EXCLUDED.search,
                        keywords = EXCLUDED.keywords,
                        total_comment = EXCLUDED.total_comment,
                        total_filtered_comment = EXCLUDED.total_filtered_comment,
                        total_like = COALESCE(EXCLUDED.total_like, videos.total_like)
                    """,
                    (
                        video_data["video_id"],
                        video_data.get("caption"),
                        video_data.get("video_url"),
                        video_data.get("search"),
                        json.dumps(video_data.get("keywords")) if video_data.get("keywords") is not None else None,
                        video_data.get("total_comment"),
                        video_data.get("total_filtered_comment"),
                        video_data.get("total_like")
                    )
                )
                
                # Flatten comments dan replies
                # from tiktok_hash_utils import tiktok_comment_hash
                flat_comments = flatten_comments_with_replies(comments)
                # Generate id_hash untuk setiap komentar
                for c in flat_comments:
                    c["id_hash"] = ""  # Placeholder jika ingin menambahkan hash khusus

                # Insert comments (bulk) dengan id_hash
                comment_rows = [
                    (
                        c.get("comment_id"),
                        video_data["video_id"],
                        c.get("username"),
                        c.get("nickname"),
                        c.get("avatar"),
                        c.get("comment"),
                        c.get("like_count", 0),
                        c.get("create_time"),
                        c.get("total_reply"),
                        c.get("parent_id"),
                        c.get("id_hash")
                    )
                    for c in flat_comments
                ]
                execute_batch(
                    cur,
                    """
                    INSERT INTO comments (comment_id, video_id, user_name, nickname, avatar, text, like_count, created_at, total_reply, parent_id, id_hash)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (comment_id) DO UPDATE SET
                        like_count = EXCLUDED.like_count
                    """,
                    comment_rows
                )
                
                # Insert sentiments (bulk)
                sentiment_rows = [
                    (
                        c.get("comment_id"),
                        c.get("sentiment", {}).get("label"),
                        c.get("sentiment", {}).get("compound"),
                        c.get("sentiment", {}).get("pos"),
                        c.get("sentiment", {}).get("neu"),
                        c.get("sentiment", {}).get("neg"),
                    )
                    for c in flat_comments if "sentiment" in c
                ]
                execute_batch(
                    cur,
                    """
                    INSERT INTO sentiments (comment_id, label, compound, pos, neu, neg)
                    VALUES (%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (comment_id) DO NOTHING
                    """,
                    sentiment_rows
                )
    finally:
        conn.close()

# hanya level 1 yang diambil untuk balasan, jadi parent_id = NULL dan isReplied = 0
def get_unreplied_comments_by_video(video_id):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT * FROM comments
                WHERE video_id = %s
                  AND (isreplied = 0 OR isreplied IS NULL)
                  AND parent_id IS NULL
                ORDER BY created_at DESC
            """, (video_id,))
            return cur.fetchall()
    finally:
        conn.close()

# Update kolom ai_answer di table comments berdasarkan comment_id
def update_ai_answer(comment_id, ai_answer):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE comments
                    SET ai_answer = %s
                    WHERE comment_id = %s
                """, (ai_answer, comment_id))
    finally:
        conn.close()

# Update kolom isReplied di table comments berdasarkan comment_id
def update_is_replied(comment_id, is_replied):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE comments
                    SET isreplied = %s
                    WHERE comment_id = %s
                """, (is_replied, comment_id))
    finally:
        conn.close()

# Update kolom captcha_status di table users_bot berdasarkan user_id
def update_captcha_status(user_id, captcha_status):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE users_bot
                    SET captcha_status = %s
                    WHERE id = %s
                """, (captcha_status, user_id))
    finally:
        conn.close()
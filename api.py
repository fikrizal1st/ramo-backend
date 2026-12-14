
from chat_ai.gemini_answer_service import GeminiAnswerService
from pydantic import BaseModel
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import binascii
import base64
import hashlib
import hmac
import json
import shutil
import sys
import os
import asyncio
import re
import secrets
import time
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Optional
import psycopg2
from psycopg2.extras import RealDictCursor
from loguru import logger

# Gemini Answer API (python package, google-generativeai)
from fastapi import Body
import os
try:
    from google import genai
except ImportError:
    genai = None

app = FastAPI(title="TikTok Scraper API", version="1.0.0")

from trend_radar import router as trend_radar_router, start_scheduler, stop_scheduler

app.include_router(trend_radar_router)

@app.on_event("startup")
async def start_trend_radar_scheduler():
    await start_scheduler()

@app.on_event("shutdown")
async def stop_trend_radar_scheduler():
    await stop_scheduler()

# Import Playwright modular
sys.path.append(os.path.join(os.path.dirname(__file__), 'tiktokautoreply'))
from tiktokautoreply.playwright_modular import open_browser_and_page, scroll_to_target_comment, auto_reply_on_comment
from tiktokautoreply.auto_reply_playwright import auto_reply_tiktok

# Import scrap_search_full_flow
import scrap_search_full_flow

# Model request untuk Playwright modular
class PlaywrightActionRequest(BaseModel):
    action: str  # open/scroll/reply
    video_url: str
    target_comment_text: str = None
    reply_text: str = None

# Endpoint API Playwright modular
@app.post("/api/playwright-action")
async def playwright_action(request: PlaywrightActionRequest, background_tasks: BackgroundTasks):
    async def do_action():
        playwright, browser, context, page = await open_browser_and_page(request.video_url)
        if request.action == "open":
            # Hanya buka browser dan video, lalu tutup otomatis
            await asyncio.get_event_loop().run_in_executor(None, input, "[PROMPT] Tekan ENTER untuk menutup browser...")
        elif request.action == "scroll":
            await scroll_to_target_comment(page, request.target_comment_text)
        elif request.action == "reply":
            el = await scroll_to_target_comment(page, request.target_comment_text)
            if el:
                await auto_reply_on_comment(page, el, request.reply_text)
        await browser.close()
        await playwright.stop()
    background_tasks.add_task(lambda: asyncio.run(do_action()))
    return {"status": "running", "message": f"Playwright action '{request.action}' started in background."}

# Model untuk request auto-reply
class AutoReplyRequest(BaseModel):
    video_url: str
    target_comment_text: str
    reply_text: str

@app.post("/api/auto-reply")
async def api_auto_reply(request: AutoReplyRequest, background_tasks: BackgroundTasks):
    """Menjalankan auto_reply_tiktok secara async di background."""
    def run_auto_reply():
        asyncio.run(auto_reply_tiktok(request.video_url, request.target_comment_text, request.reply_text))
    background_tasks.add_task(run_auto_reply)
    return {"status": "running", "message": "Auto reply process started in background."}

# Model untuk request scrap search full flow
class ScrapSearchRequest(BaseModel):
    search: List[str]  # Bisa multiple kata, contoh ["hp", "samsung"]
    max: int = 20
    output: str = "data"
    scroll: int = 5
    keywords: Optional[List[str]] = None  # Bisa multiple keywords atau kosong

@app.post("/api/scrap-search-flow")
async def api_scrap_search_flow(request: ScrapSearchRequest, background_tasks: BackgroundTasks):
    """Menjalankan scrap_search_full_flow secara background.
    
    Contoh request:
    {
        "search": ["hp", "samsung"],
        "max": 20,
        "output": "data",
        "scroll": 5,
        "keywords": ["bagus", "sempurna"]
    }
    """
    def run_scrap():
        try:
            # Simulate argparse namespace
            class Args:
                def __init__(self):
                    self.search = request.search
                    self.max = request.max
                    self.output = request.output
                    self.scroll = request.scroll
                    self.keywords = request.keywords if request.keywords else []
            
            # Override sys.argv untuk main() function
            original_argv = sys.argv
            sys.argv = [
                'scrap_search_full_flow.py',
                '--search', ' '.join(request.search),
                '--max', str(request.max),
                '--output', request.output,
                '--scroll', str(request.scroll)
            ]
            if request.keywords:
                sys.argv.extend(['--keywords', ' '.join(request.keywords)])
            
            logger.info(f"Starting scrap_search_full_flow with args: {sys.argv}")
            scrap_search_full_flow.main()
            sys.argv = original_argv
            logger.info("scrap_search_full_flow completed successfully")
        except Exception as e:
            logger.error(f"Error in scrap_search_full_flow: {e}")
    
    background_tasks.add_task(run_scrap)
    return {
        "status": "searching",
        "message": f"Scraping video IDs for search '{' '.join(request.search)}' started in background.",
        "search_query": ' '.join(request.search),
        "max_videos": request.max,
        "output_folder": request.output,
        "keywords": request.keywords if request.keywords else []
    }

# Enable CORS untuk frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_CONN_STR = "postgres://hellomarket:hellomarketpassword@104.248.98.169:5432/tiktokscrapper"

def get_db_connection():
    return psycopg2.connect(DB_CONN_STR)

AUTH_TOKEN_TTL_SECONDS = 60 * 60
PASSWORD_HASH_ITERATIONS = 600_000
dashboard_bearer_scheme = HTTPBearer(auto_error=False)


class DashboardRegisterRequest(BaseModel):
    username: str
    email: str
    password: str


class DashboardLoginRequest(BaseModel):
    email: str
    password: str


class DashboardUserResponse(BaseModel):
    id: int
    username: str
    email: str


def _auth_secret() -> bytes:
    secret = os.getenv("AUTH_SECRET_KEY", "")
    if len(secret) < 32:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured. Set AUTH_SECRET_KEY to at least 32 characters.",
        )
    return secret.encode("utf-8")


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_HASH_ITERATIONS
    )
    return "pbkdf2_sha256${}${}${}".format(
        PASSWORD_HASH_ITERATIONS,
        base64.urlsafe_b64encode(salt).decode("ascii"),
        base64.urlsafe_b64encode(password_hash).decode("ascii"),
    )


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, encoded_salt, encoded_hash = stored_hash.split("$")
        if algorithm != "pbkdf2_sha256" or int(iterations) != PASSWORD_HASH_ITERATIONS:
            return False
        expected_hash = base64.urlsafe_b64decode(encoded_hash.encode("ascii"))
        actual_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            base64.urlsafe_b64decode(encoded_salt.encode("ascii")),
            int(iterations),
        )
        return hmac.compare_digest(actual_hash, expected_hash)
    except (ValueError, TypeError):
        return False


def _encode_token_part(value: dict) -> str:
    return base64.urlsafe_b64encode(
        json.dumps(value, separators=(",", ":")).encode("utf-8")
    ).rstrip(b"=").decode("ascii")


def _create_access_token(user_id: int, secret: bytes) -> str:
    now = int(time.time())
    header = _encode_token_part({"alg": "HS256", "typ": "JWT"})
    payload = _encode_token_part(
        {"sub": str(user_id), "iat": now, "exp": now + AUTH_TOKEN_TTL_SECONDS}
    )
    signing_input = "{}.{}".format(header, payload).encode("ascii")
    signature = hmac.new(secret, signing_input, hashlib.sha256).digest()
    encoded_signature = base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")
    return "{}.{}.{}".format(header, payload, encoded_signature)


def _decode_access_token(token: str, secret: bytes) -> int:
    try:
        header_part, payload_part, signature_part = token.split(".")
        signing_input = "{}.{}".format(header_part, payload_part).encode("ascii")
        expected_signature = hmac.new(secret, signing_input, hashlib.sha256).digest()
        supplied_signature = base64.urlsafe_b64decode(
            signature_part + "=" * (-len(signature_part) % 4)
        )
        if not hmac.compare_digest(expected_signature, supplied_signature):
            raise ValueError("Invalid token signature")

        payload = json.loads(
            base64.urlsafe_b64decode(payload_part + "=" * (-len(payload_part) % 4))
        )
        header = json.loads(
            base64.urlsafe_b64decode(header_part + "=" * (-len(header_part) % 4))
        )
        if (
            not isinstance(header, dict)
            or not isinstance(payload, dict)
            or header.get("alg") != "HS256"
            or int(payload["exp"]) <= int(time.time())
            or not str(payload["sub"]).isdigit()
        ):
            raise ValueError("Invalid token claims")
        return int(payload["sub"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError, binascii.Error):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_current_dashboard_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(dashboard_bearer_scheme),
) -> dict:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Bearer access token required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = _decode_access_token(credentials.credentials, _auth_secret())
    conn = get_db_conn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT id, username, email FROM dashboard_users WHERE id = %s",
                (user_id,),
            )
            user = cur.fetchone()
        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired access token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return dict(user)
    finally:
        conn.close()


@app.post("/api/auth/register", response_model=DashboardUserResponse, status_code=201)
def register_dashboard_user(request: DashboardRegisterRequest):
    username = request.username.strip()
    email = request.email.strip().lower()
    if not 3 <= len(username) <= 50:
        raise HTTPException(status_code=422, detail="Username must be 3 to 50 characters.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 254:
        raise HTTPException(status_code=422, detail="A valid email address is required.")
    if not 8 <= len(request.password) <= 128:
        raise HTTPException(status_code=422, detail="Password must be 8 to 128 characters.")

    _auth_secret()
    conn = get_db_conn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO dashboard_users (username, email, password_hash)
                VALUES (%s, %s, %s)
                RETURNING id, username, email
                """,
                (username, email, _hash_password(request.password)),
            )
            user = cur.fetchone()
        conn.commit()
        return user
    except psycopg2.IntegrityError as exc:
        conn.rollback()
        raise HTTPException(
            status_code=409, detail="Username or email is already registered."
        ) from exc
    finally:
        conn.close()


@app.post("/api/auth/login")
def login_dashboard_user(request: DashboardLoginRequest):
    email = request.email.strip().lower()
    if (
        not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        or len(email) > 254
        or not 1 <= len(request.password) <= 128
    ):
        raise HTTPException(status_code=422, detail="Email and password are required.")

    secret = _auth_secret()
    conn = get_db_conn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, username, email, password_hash
                FROM dashboard_users
                WHERE email = %s
                """,
                (email,),
            )
            user = cur.fetchone()
        if user is None or not _verify_password(request.password, user["password_hash"]):
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return {
            "access_token": _create_access_token(user["id"], secret),
            "token_type": "bearer",
            "expires_in": AUTH_TOKEN_TTL_SECONDS,
            "user": {
                "id": user["id"],
                "username": user["username"],
                "email": user["email"],
            },
        }
    finally:
        conn.close()


@app.get("/api/auth/me", response_model=DashboardUserResponse)
def get_dashboard_current_user(
    current_user: dict = Depends(get_current_dashboard_user),
):
    return current_user


# Pydantic Models
class SentimentModel(BaseModel):
    label: str
    compound: float
    pos: float
    neu: float
    neg: float

class CommentModel(BaseModel):
    comment_id: str
    user_name: Optional[str]
    nickname: Optional[str]
    avatar: Optional[str]
    text: str
    like_count: int
    created_at: str
    total_reply: Optional[int]
    sentiment: Optional[SentimentModel]
    replies: List['CommentModel'] = []

CommentModel.update_forward_refs()

class VideoModel(BaseModel):
    id: int
    video_id: str
    keyword: Optional[str]
    caption: Optional[str] = None
    video_url: Optional[str] = None
    total_like: Optional[int] = None
    scraped_at: str
    comment_count: int
    sentiment_stats: Optional[dict] = None

# API Endpoints

@app.get("/api/videos")
async def get_all_videos():
    """Get all video IDs dengan jumlah komentar dan sentiment stats"""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT 
                    v.id,
                    v.video_id,
                    v.caption,
                    v.video_url,
                    v.scraped_at,
                    v.search,
                    v.keywords,
                    v.total_comment,
                    v.total_like,
                    (
                        SELECT COALESCE(SUM(c2.like_count), 0)
                        FROM comments c2
                        WHERE c2.video_id = v.video_id
                    ) AS comment_likes_total,
                    COUNT(c.id) as comment_count,
                    SUM(CASE WHEN s.label = 'positive' THEN 1 ELSE 0 END) as positive_count,
                    SUM(CASE WHEN s.label = 'negative' THEN 1 ELSE 0 END) as negative_count,
                    SUM(CASE WHEN s.label = 'neutral' THEN 1 ELSE 0 END) as neutral_count,
                    ROUND(AVG(s.compound)::numeric, 2) as avg_compound
                FROM videos v
                LEFT JOIN comments c ON v.video_id = c.video_id AND c.parent_id IS NULL
                LEFT JOIN sentiments s ON c.comment_id = s.comment_id
                GROUP BY v.id, v.video_id, v.caption, v.video_url, v.scraped_at, v.search, v.keywords, v.total_like
                ORDER BY v.scraped_at DESC
            """)
            videos = cur.fetchall()
            # Convert datetime to string dan build sentiment stats
            result = []
            import json
            for video in videos:
                if video['scraped_at']:
                    video['scraped_at'] = str(video['scraped_at'])
                
                # Hitung total sentimen
                pos_count = int(video['positive_count'] or 0)
                neg_count = int(video['negative_count'] or 0)
                neu_count = int(video['neutral_count'] or 0)
                total_sentiment = pos_count + neg_count + neu_count
                
                # Tentukan sentimen dominan
                dominant_sentiment = "neutral"
                dominant_count = neu_count
                if pos_count > dominant_count:
                    dominant_sentiment = "positive"
                    dominant_count = pos_count
                elif neg_count > dominant_count:
                    dominant_sentiment = "negative"
                    dominant_count = neg_count
                
                # Hitung percentage
                sentiment_stats = {
                    'positive': pos_count,
                    'negative': neg_count,
                    'neutral': neu_count,
                    'avg_compound': float(video['avg_compound'] or 0),
                    'dominant_sentiment': dominant_sentiment,
                    'total_sentiments': total_sentiment
                }
                
                if total_sentiment > 0:
                    sentiment_stats['positive_percentage'] = round((pos_count / total_sentiment) * 100, 2)
                    sentiment_stats['negative_percentage'] = round((neg_count / total_sentiment) * 100, 2)
                    sentiment_stats['neutral_percentage'] = round((neu_count / total_sentiment) * 100, 2)
                
                # Remove old sentiment fields dan add stats
                del video['positive_count']
                del video['negative_count']
                del video['neutral_count']
                del video['avg_compound']
                video['sentiment_stats'] = sentiment_stats
                # Parse keywords jika tidak None
                if video.get('keywords'):
                    try:
                        video['keywords'] = json.loads(video['keywords'])
                    except Exception:
                        pass
                result.append(video)
            return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@app.get("/api/videos/{video_id}")
async def get_video_detail(video_id: str):
    """Get detail video by ID"""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT * FROM videos WHERE video_id = %s
            """, (video_id,))
            video = cur.fetchone()
            if not video:
                raise HTTPException(status_code=404, detail="Video not found")
            # Parse keywords jika tidak None
            import json
            if video.get('keywords'):
                try:
                    video['keywords'] = json.loads(video['keywords'])
                except Exception:
                    pass
            return video
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

def build_comment_tree(comments_data):
    """Build hierarchical comment structure dari flat data"""
    comments_dict = {c['comment_id']: {**c, 'replies': []} for c in comments_data}
    
    root_comments = []
    for c in comments_data:
        if c['parent_id'] is None:
            root_comments.append(comments_dict[c['comment_id']])
        else:
            if c['parent_id'] in comments_dict:
                comments_dict[c['parent_id']]['replies'].append(comments_dict[c['comment_id']])
    
    return root_comments

@app.get("/api/videos/{video_id}/comments")
async def get_comments_by_video(video_id: str, include_sentiment: bool = True):
    """Get all comments by video ID dengan sentiment"""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Check video exists
            cur.execute("SELECT * FROM videos WHERE video_id = %s", (video_id,))
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="Video not found")
            
            # Get comments dengan sentiment
            if include_sentiment:
                cur.execute("""
                    SELECT 
                        c.comment_id,
                        c.video_id,
                        c.user_name,
                        c.nickname,
                        c.avatar,
                        c.text,
                        c.like_count,
                        c.created_at,
                        c.total_reply,
                        c.parent_id,
                        c.isreplied,
                        c.ai_answer,
                        s.label,
                        s.compound,
                        s.pos,
                        s.neu,
                        s.neg
                    FROM comments c
                    LEFT JOIN sentiments s ON c.comment_id = s.comment_id
                    WHERE c.video_id = %s
                    ORDER BY c.parent_id NULLS FIRST, c.created_at DESC
                """, (video_id,))
            else:
                cur.execute("""
                    SELECT 
                        c.comment_id,
                        c.video_id,
                        c.user_name,
                        c.nickname,
                        c.avatar,
                        c.text,
                        c.like_count,
                        c.created_at,
                        c.total_reply,
                        c.parent_id,
                        c.isreplied,
                        c.ai_answer
                    FROM comments c
                    WHERE c.video_id = %s
                    ORDER BY c.parent_id NULLS FIRST, c.created_at DESC
                """, (video_id,))
            
            comments_data = cur.fetchall()
            
            # Format sentiment untuk setiap komentar
            formatted_comments = []
            for c in comments_data:
                comment = {
                    'comment_id': c['comment_id'],
                    'user_name': c['user_name'],
                    'nickname': c['nickname'],
                    'avatar': c['avatar'],
                    'text': c['text'],
                    'like_count': c['like_count'],
                    'created_at': str(c['created_at']),
                    'total_reply': c['total_reply'],
                    'parent_id': c['parent_id'],
                    'is_replied': c['isreplied'],
                    'ai_answer': c['ai_answer']
                }
                
                if include_sentiment and c.get('label'):
                    comment['sentiment'] = {
                        'label': c['label'],
                        'compound': float(c['compound']),
                        'pos': float(c['pos']),
                        'neu': float(c['neu']),
                        'neg': float(c['neg'])
                    }
                
                formatted_comments.append(comment)
            
            # Build tree structure
            comment_tree = build_comment_tree(formatted_comments)
            
            return {
                'video_id': video_id,
                'total_comments': len(formatted_comments),
                'comments': comment_tree
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@app.get("/api/videos/{video_id}/sentiment-stats")
async def get_sentiment_stats(video_id: str):
    """Get sentiment statistics untuk video"""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT 
                    s.label,
                    COUNT(*) as count,
                    ROUND(AVG(s.compound)::numeric, 2) as avg_compound,
                    ROUND(AVG(s.pos)::numeric, 2) as avg_pos,
                    ROUND(AVG(s.neu)::numeric, 2) as avg_neu,
                    ROUND(AVG(s.neg)::numeric, 2) as avg_neg
                FROM sentiments s
                JOIN comments c ON s.comment_id = c.comment_id
                WHERE c.video_id = %s
                GROUP BY s.label
            """, (video_id,))
            
            stats = cur.fetchall()
            if not stats:
                raise HTTPException(status_code=404, detail="No sentiment data for this video")
            
            return {
                'video_id': video_id,
                'sentiment_stats': [dict(row) for row in stats]
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@app.get("/api/keywords")
async def get_all_keywords():
    """Get all unique keywords"""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT DISTINCT keyword, COUNT(*) as video_count
                FROM videos
                WHERE keyword IS NOT NULL
                GROUP BY keyword
                ORDER BY video_count DESC
            """)
            return cur.fetchall()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@app.get("/api/stats/total-comments", dependencies=[Depends(get_current_dashboard_user)])
async def get_total_comments_stats():
    """Get total comments scrapped untuk dashboard"""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Get total comments dan videos
            cur.execute("""
                SELECT 
                    COUNT(DISTINCT v.id) as total_videos,
                    COUNT(DISTINCT c.id) as total_comments,
                    SUM(CASE WHEN s.label = 'positive' THEN 1 ELSE 0 END) as positive_comments,
                    SUM(CASE WHEN s.label = 'negative' THEN 1 ELSE 0 END) as negative_comments,
                    SUM(CASE WHEN s.label = 'neutral' THEN 1 ELSE 0 END) as neutral_comments,
                    ROUND(AVG(s.compound)::numeric, 2) as overall_avg_compound
                FROM videos v
                LEFT JOIN comments c ON v.video_id = c.video_id
                LEFT JOIN sentiments s ON c.comment_id = s.comment_id
            """)
            
            stats = cur.fetchone()
            cur.execute("""
                SELECT
                    COALESCE(SUM(total_like), 0) AS total_video_likes,
                    COUNT(total_like) AS video_likes_counted
                FROM videos
            """)
            video_likes = cur.fetchone()
            cur.execute("""
                SELECT COALESCE(SUM(like_count), 0) AS total_comment_likes
                FROM comments
            """)
            comment_likes = cur.fetchone()
            
            # Hitung total sentimen
            total_comments = int(stats['total_comments'] or 0)
            positive = int(stats['positive_comments'] or 0)
            negative = int(stats['negative_comments'] or 0)
            neutral = int(stats['neutral_comments'] or 0)
            
            # Tentukan sentiment dominan overall
            dominant_sentiment = "neutral"
            if positive > negative and positive > neutral:
                dominant_sentiment = "positive"
            elif negative > positive and negative > neutral:
                dominant_sentiment = "negative"
            
            result = {
                'total_videos': int(stats['total_videos'] or 0),
                'total_comments': total_comments,
                'total_video_likes': int(video_likes['total_video_likes'] or 0),
                'video_likes_counted': int(video_likes['video_likes_counted'] or 0),
                'total_comment_likes': int(comment_likes['total_comment_likes'] or 0),
                'sentiment_breakdown': {
                    'positive': positive,
                    'negative': negative,
                    'neutral': neutral,
                    'overall_avg_compound': float(stats['overall_avg_compound'] or 0),
                    'dominant_sentiment': dominant_sentiment
                }
            }
            
            # Hitung percentage jika ada comments
            if total_comments > 0:
                result['sentiment_breakdown']['positive_percentage'] = round((positive / total_comments) * 100, 2)
                result['sentiment_breakdown']['negative_percentage'] = round((negative / total_comments) * 100, 2)
                result['sentiment_breakdown']['neutral_percentage'] = round((neutral / total_comments) * 100, 2)
            
            return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@app.get("/api/dashboard", dependencies=[Depends(get_current_dashboard_user)])
async def get_dashboard_data(days: int = Query(30, ge=1, le=365)):
    """Get summary, trend, sentiment, topics, and recent videos for the dashboard."""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT
                    COUNT(*) AS total_videos,
                    COALESCE(SUM(total_comment), 0) AS total_comments,
                    COALESCE(SUM(total_filtered_comment), 0) AS filtered_comments,
                    COALESCE(SUM(total_like), 0) AS total_video_likes,
                    COUNT(total_like) AS video_likes_counted
                FROM videos
            """)
            summary = cur.fetchone()

            cur.execute("""
                SELECT COALESCE(SUM(like_count), 0) AS total_comment_likes
                FROM comments
            """)
            comment_likes_total = cur.fetchone()["total_comment_likes"]

            cur.execute("""
                SELECT
                    COUNT(*) FILTER (WHERE label = 'positive') AS positive,
                    COUNT(*) FILTER (WHERE label = 'neutral') AS neutral,
                    COUNT(*) FILTER (WHERE label = 'negative') AS negative
                FROM sentiments
            """)
            sentiment_row = cur.fetchone()
            sentiment_counts = {
                label: int(sentiment_row[label] or 0)
                for label in ("positive", "neutral", "negative")
            }
            sentiment_total = sum(sentiment_counts.values())
            sentiment_distribution = {
                label: {
                    "count": count,
                    "percentage": round(count / sentiment_total * 100, 1)
                    if sentiment_total else 0,
                }
                for label, count in sentiment_counts.items()
            }

            cur.execute("""
                SELECT
                    scraped_at::date AS date,
                    SUM(COALESCE(total_comment, 0)) AS comment_count
                FROM videos
                WHERE scraped_at >= CURRENT_DATE - (%s * INTERVAL '1 day')
                GROUP BY scraped_at::date
                ORDER BY date
            """, (days,))
            comment_trend = [
                {
                    "date": row["date"].isoformat(),
                    "comment_count": int(row["comment_count"] or 0),
                }
                for row in cur.fetchall()
            ]

            cur.execute("""
                SELECT
                    COALESCE(NULLIF(BTRIM(search), ''), 'Tanpa topik') AS topic,
                    SUM(COALESCE(total_filtered_comment, 0)) AS comment_count
                FROM videos
                GROUP BY COALESCE(NULLIF(BTRIM(search), ''), 'Tanpa topik')
                HAVING SUM(COALESCE(total_filtered_comment, 0)) > 0
                ORDER BY comment_count DESC, topic
                LIMIT 5
            """)
            top_topics = [
                {
                    "topic": row["topic"],
                    "comment_count": int(row["comment_count"] or 0),
                }
                for row in cur.fetchall()
            ]

            cur.execute("""
                SELECT
                    video_id,
                    COALESCE(NULLIF(BTRIM(search), ''), 'Tanpa topik') AS topic,
                    video_url,
                    caption,
                    total_like,
                    scraped_at
                FROM videos
                WHERE total_like IS NOT NULL
                ORDER BY total_like DESC, scraped_at DESC NULLS LAST
                LIMIT 5
            """)
            top_likes = [
                {
                    "video_id": row["video_id"],
                    "topic": row["topic"],
                    "video_url": row["video_url"],
                    "caption": row["caption"],
                    "total_like": int(row["total_like"]),
                    "scraped_at": row["scraped_at"].isoformat()
                    if row["scraped_at"] else None,
                }
                for row in cur.fetchall()
            ]

            cur.execute("""
                SELECT
                    v.video_id,
                    COALESCE(NULLIF(BTRIM(v.search), ''), 'Tanpa topik') AS topic,
                    COALESCE(v.total_filtered_comment, 0) AS comment_count,
                    v.total_like,
                    (
                        SELECT COALESCE(SUM(c2.like_count), 0)
                        FROM comments c2
                        WHERE c2.video_id = v.video_id
                    ) AS comment_likes_total,
                    COALESCE((
                        SELECT s.label
                        FROM sentiments s
                        JOIN comments c ON c.comment_id = s.comment_id
                        WHERE c.video_id = v.video_id
                        GROUP BY s.label
                        ORDER BY COUNT(*) DESC, s.label
                        LIMIT 1
                    ), 'unknown') AS sentiment,
                    v.scraped_at
                FROM videos v
                ORDER BY v.scraped_at DESC NULLS LAST
                LIMIT 10
            """)
            recent_videos = []
            for row in cur.fetchall():
                recent_videos.append({
                    "video_id": row["video_id"],
                    "topic": row["topic"],
                    "comment_count": int(row["comment_count"] or 0),
                    "total_like": int(row["total_like"])
                    if row["total_like"] is not None else None,
                    "comment_likes_total": int(row["comment_likes_total"] or 0),
                    "sentiment": row["sentiment"],
                    "scraped_at": row["scraped_at"].isoformat()
                    if row["scraped_at"] else None,
                })

            return {
                "summary": {
                    "total_videos": int(summary["total_videos"] or 0),
                    "total_comments": int(summary["total_comments"] or 0),
                    "filtered_comments": int(summary["filtered_comments"] or 0),
                    "total_likes": int(summary["total_video_likes"] or 0),
                    "total_video_likes": int(summary["total_video_likes"] or 0),
                    "video_likes_counted": int(summary["video_likes_counted"] or 0),
                    "total_comment_likes": int(comment_likes_total or 0),
                    "positive_percentage": sentiment_distribution["positive"]["percentage"],
                    "negative_percentage": sentiment_distribution["negative"]["percentage"],
                },
                "comment_trend": comment_trend,
                "sentiment_distribution": sentiment_distribution,
                "top_topics": top_topics,
                "top_likes": top_likes,
                "recent_videos": recent_videos,
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()


# Pastikan import datetime sebelum deklarasi UserBot
from datetime import datetime

# --- Upload cookies file ---
@app.post('/api/users-bot/upload-cookies')
async def upload_cookies_file(user_id: int = Form(...), username: str = Form(...), file: UploadFile = File(...)):
    """
    Upload cookies file (JSON) untuk user bot tertentu.
    File akan disimpan ke folder tiktokautoreply/cookies/[username]_cookies.json
    Setelah upload, kolom cookies di tabel users_bot akan diupdate sesuai userId.
    """
    import json
    cookies_dir = os.path.join(os.path.dirname(__file__), 'tiktokautoreply', 'cookies')
    os.makedirs(cookies_dir, exist_ok=True)
    filename = f"{username}_cookies.json"
    file_path = os.path.join(cookies_dir, filename)
    # Simpan file
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    # Baca isi file JSON
    with open(file_path, "r", encoding="utf-8") as f:
        cookies_json = json.load(f)
    # Update kolom cookies di DB
    conn = get_db_conn()
    cur = conn.cursor()
    from psycopg2.extras import Json
    cur.execute("UPDATE users_bot SET cookies = %s, last_updated = CURRENT_TIMESTAMP WHERE id = %s", (Json(cookies_json), user_id))
    conn.commit()
    cur.close(); conn.close()
    return {"status": "success", "filename": filename, "user_id": user_id}


# ================= USERS BOT CRUD SECTION =================

from db_utils import get_db_conn

# --- Model UsersBot ---
class UserBot(BaseModel):
    id: Optional[int] = None
    username: str
    email: str
    status: Optional[str] = None
    connection_status: Optional[str] = None
    captcha_status: Optional[str] = None
    cookies: Optional[dict] = None
    description: Optional[str] = None
    default_prompt_ai: Optional[str] = None
    default_answer: Optional[str] = None
    last_updated: Optional[datetime] = None



# --- CREATE ---
@app.post('/api/users-bot', response_model=UserBot)
def create_user_bot(user: UserBot):
    conn = get_db_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute('''
        INSERT INTO users_bot (username, email, status, connection_status, captcha_status, cookies, description, default_prompt_ai, default_answer, last_updated)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
        RETURNING *
    ''', (
        user.username, user.email, user.status, user.connection_status, user.captcha_status,
        psycopg2.extras.Json(user.cookies) if user.cookies else None,
        user.description, user.default_prompt_ai, user.default_answer
    ))
    result = cur.fetchone()
    conn.commit()
    cur.close(); conn.close()
    return result

# --- READ ALL ---
@app.get('/api/users-bot', response_model=List[UserBot])
def get_all_users_bot():
    conn = get_db_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute('SELECT * FROM users_bot ORDER BY id DESC')
    result = cur.fetchall()
    cur.close(); conn.close()
    return result

# --- READ ONE ---
@app.get('/api/users-bot/{user_id}', response_model=UserBot)
def get_user_bot(user_id: int):
    conn = get_db_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute('SELECT * FROM users_bot WHERE id = %s', (user_id,))
    result = cur.fetchone()
    cur.close(); conn.close()
    if not result:
        raise HTTPException(status_code=404, detail='User not found')
    return result

# --- UPDATE ---
@app.put('/api/users-bot/{user_id}', response_model=UserBot)
def update_user_bot(user_id: int, user: UserBot):
    conn = get_db_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute('''
        UPDATE users_bot SET
            username=%s, email=%s, status=%s, connection_status=%s, captcha_status=%s,
            cookies=%s, description=%s, default_prompt_ai=%s, default_answer=%s, last_updated=CURRENT_TIMESTAMP
        WHERE id=%s RETURNING *
    ''', (
        user.username, user.email, user.status, user.connection_status, user.captcha_status,
        psycopg2.extras.Json(user.cookies) if user.cookies else None,
        user.description, user.default_prompt_ai, user.default_answer, user_id
    ))
    result = cur.fetchone()
    conn.commit()
    cur.close(); conn.close()
    if not result:
        raise HTTPException(status_code=404, detail='User not found')
    return result

# --- DELETE ---
@app.delete('/api/users-bot/{user_id}')
def delete_user_bot(user_id: int):
    conn = get_db_conn()
    cur = conn.cursor()
    cur.execute('DELETE FROM users_bot WHERE id = %s', (user_id,))
    conn.commit()
    cur.close(); conn.close()
    return {"status": "deleted"}


# ===== Gemini Answer API =====
class GeminiAnswerRequest(BaseModel):
    question: str
    system_prompt: str = None

@app.post('/api/gemini/answer')
def gemini_generate_answer(req: GeminiAnswerRequest):
    service = GeminiAnswerService()
    answer = service.generate_answer(req.question, req.system_prompt)
    return {"answer": answer}



class GeminiPythonAnswerRequest(BaseModel):
    question: str
    system_prompt: str = None
    model: str = "gemini-3-flash-preview"

@app.post('/api/gemini/answer-python')
def gemini_generate_answer_python(req: GeminiPythonAnswerRequest = Body(...)):
    if genai is None:
        return {"error": "google-generativeai package not installed. Run: pip install google-generativeai"}
    api_key = os.getenv("GEMINI_API_KEY") or "AIzaSyBHimg4F7Hn3HQcPoQ9kyvOzXB0sbYP3YU"
    # Set API key langsung ke env agar genai.Client() bisa akses
    os.environ["GEMINI_API_KEY"] = api_key
    client = genai.Client()
    prompt = req.question if not req.system_prompt else f"{req.system_prompt}\n{req.question}"
    response = client.models.generate_content(
        model=req.model,
        contents=prompt
    )
    return {"answer": getattr(response, "text", str(response))}


# Pastikan import batch_script sudah benar
from tiktokautoreply.batch_script import auto_reply_batch

# Model request untuk trigger batch auto-reply
class BatchAutoReplyRequest(BaseModel):
    video_id: str
    video_url: str
    user_id: int

@app.post("/api/trigger-auto-reply")
def trigger_auto_reply(request: BatchAutoReplyRequest, background_tasks: BackgroundTasks):
    from tiktokautoreply.batch_script import auto_reply_batch
    background_tasks.add_task(auto_reply_batch, request.video_id, request.video_url, request.user_id)
    return {"status": "Auto reply batch started", "video_id": request.video_id, "user_id": request.user_id}

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "ok"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

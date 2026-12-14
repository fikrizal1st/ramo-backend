### Generate Answer with Gemini LLM (Python Package)
**Endpoint:** `POST /api/gemini/answer-python`

**Description:** Generate jawaban dari Google Gemini LLM menggunakan library google-generativeai (bukan REST API manual).

**cURL:**
```bash
curl -X POST "http://localhost:8000/api/gemini/answer-python" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "Apa itu AI?",
    "system_prompt": "Jawab singkat dan mudah dimengerti.",
    "model": "gemini-3-flash-preview"
  }'
```
<!-- 
### Generate Answer with Gemini LLM
**Endpoint:** `POST /api/gemini/answer`

**Description:** Generate jawaban dari Google Gemini LLM berdasarkan pertanyaan dan system prompt opsional.

**cURL:**
```bash
curl -X POST "http://localhost:8000/api/gemini/answer" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "Apa itu TikTok?",
    "system_prompt": "Jawab singkat dan jelas."
  }'
``` -->

### Upload Cookies File
**Endpoint:** `POST /api/users-bot/upload-cookies`

**Description:** Upload cookies file (JSON) untuk user bot tertentu. File akan disimpan ke folder tiktokautoreply/cookies/[username]_cookies.json dan kolom cookies di tabel users_bot akan diupdate sesuai userId.

**cURL:**
```bash
curl -X POST "http://localhost:8000/api/users-bot/upload-cookies" \
  -F "user_id=1" \
  -F "username=bot1" \
  -F "file=@/path/to/your/cookies.json"
```

# TikTok Scraper API Documentation

## 📌 Base URL
```
http://localhost:8000
```

---

## 🔍 REST API Endpoints

### Dashboard Authentication

Dashboard accounts use a separate `dashboard_users` table; they are not TikTok bot accounts.
Apply the migration before using registration:

```bash
psql -d tiktokscrapper -f migrate_add_dashboard_auth.sql
```

Set `AUTH_SECRET_KEY` in the API server environment to a random secret of at least 32 characters.
Do not commit the secret. Access tokens expire after one hour.

### Register a dashboard account
**Endpoint:** `POST /api/auth/register`

**Request:**
```json
{
  "username": "dashboard-user",
  "email": "user@example.com",
  "password": "at-least-8-characters"
}
```

Username must be 3–50 characters; password must be 8–128 characters.
Duplicate usernames or emails return `409 Conflict`.

### Log in
**Endpoint:** `POST /api/auth/login`

Send `email` and `password` as JSON. The response includes a bearer access token:
```json
{
  "access_token": "<token>",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": 1,
    "username": "dashboard-user",
    "email": "user@example.com"
  }
}
```

Send it on protected dashboard requests as `Authorization: Bearer <token>`.
`GET /api/auth/me` returns the authenticated account.
`GET /api/dashboard` and `GET /api/stats/total-comments` require authentication.
Other REST endpoints retain their existing unauthenticated behavior.

### 1. Health Check
**Endpoint:** `GET /api/health`

**Description:** Check if API is running

**cURL:**
```bash
curl -X GET "http://localhost:8000/api/health"
```

**Response:**
```json
{
  "status": "ok"
}
```

---

### 2. Get All Videos
**Endpoint:** `GET /api/videos`

**Description:** Get all scraped videos with comment count and sentiment statistics

**cURL:**
```bash
curl -X GET "http://localhost:8000/api/videos" \
  -H "Content-Type: application/json"
```

**Response:**
```json
[
  {
    "id": 1,
    "video_id": "7550301623537454342",
    "keyword": "hp samsung",
    "caption": "Smartphone terbaru dari Samsung",
    "video_url": "https://www.tiktok.com/@...",
    "scraped_at": "2024-02-17 10:30:45.123456",
    "total_like": 40400,
    "comment_likes_total": 1234,
    "comment_count": 156,
    "sentiment_stats": {
      "positive": 95,
      "negative": 25,
      "neutral": 36,
      "avg_compound": 0.45,
      "dominant_sentiment": "positive",
      "total_sentiments": 156,
      "positive_percentage": 60.90,
      "negative_percentage": 16.03,
      "neutral_percentage": 23.08
    }
  }
]
```

---

### 3. Get Video Detail
**Endpoint:** `GET /api/videos/{video_id}`

**Description:** Get specific video details

**cURL:**
```bash
curl -X GET "http://localhost:8000/api/videos/7550301623537454342" \
  -H "Content-Type: application/json"
```

**Response:**
```json
{
  "id": 1,
  "video_id": "7550301623537454342",
  "keyword": "hp samsung",
  "caption": "Smartphone terbaru dari Samsung",
  "video_url": "https://www.tiktok.com/@...",
  "total_like": 40400,
  "scraped_at": "2024-02-17 10:30:45.123456"
}
```

---

### 4. Get Comments by Video
**Endpoint:** `GET /api/videos/{video_id}/comments`

**Description:** Get all comments for a specific video with sentiment analysis (supports tree structure)

**Query Parameters:**
- `include_sentiment` (optional, default: true) - Include sentiment data

**cURL:**
```bash
curl -X GET "http://localhost:8000/api/videos/7550301623537454342/comments?include_sentiment=true" \
  -H "Content-Type: application/json"
```

**Response:**
```json
{
  "video_id": "7550301623537454342",
  "total_comments": 156,
  "comments": [
    {
      "comment_id": "comm_001",
      "user_name": "user123",
      "nickname": "John Doe",
      "avatar": "https://...",
      "text": "Bagus banget produknya!",
      "like_count": 45,
      "created_at": "2024-02-17 10:35:22",
      "total_reply": 3,
      "parent_id": null,
      "sentiment": {
        "label": "positive",
        "compound": 0.78,
        "pos": 0.85,
        "neu": 0.15,
        "neg": 0.0
      },
      "replies": [
        {
          "comment_id": "comm_002",
          "user_name": "user456",
          "nickname": "Jane Smith",
          "avatar": "https://...",
          "text": "Setuju! Harganya juga terjangkau",
          "like_count": 12,
          "created_at": "2024-02-17 10:45:00",
          "total_reply": 0,
          "parent_id": "comm_001",
          "sentiment": {
            "label": "positive",
            "compound": 0.68,
            "pos": 0.72,
            "neu": 0.28,
            "neg": 0.0
          }
        }
      ]
    }
  ]
}
```

---

### 5. Get Sentiment Stats for Video
**Endpoint:** `GET /api/videos/{video_id}/sentiment-stats`

**Description:** Get sentiment statistics summary for a specific video

**cURL:**
```bash
curl -X GET "http://localhost:8000/api/videos/7550301623537454342/sentiment-stats" \
  -H "Content-Type: application/json"
```

**Response:**
```json
{
  "video_id": "7550301623537454342",
  "sentiment_stats": [
    {
      "label": "positive",
      "count": 95,
      "avg_compound": 0.72,
      "avg_pos": 0.78,
      "avg_neu": 0.18,
      "avg_neg": 0.04
    },
    {
      "label": "negative",
      "count": 25,
      "avg_compound": -0.65,
      "avg_pos": 0.05,
      "avg_neu": 0.20,
      "avg_neg": 0.75
    },
    {
      "label": "neutral",
      "count": 36,
      "avg_compound": 0.02,
      "avg_pos": 0.15,
      "avg_neu": 0.70,
      "avg_neg": 0.15
    }
  ]
}
```

---

### 6. Get All Keywords
**Endpoint:** `GET /api/keywords`

**Description:** Get all unique keywords with video count for each

**cURL:**
```bash
curl -X GET "http://localhost:8000/api/keywords" \
  -H "Content-Type: application/json"
```

**Response:**
```json
[
  {
    "keyword": "hp samsung",
    "video_count": 5
  },
  {
    "keyword": "motor vario 150",
    "video_count": 3
  },
  {
    "keyword": "pintu",
    "video_count": 2
  }
]
```

---

### 7. Get Total Comments Stats
**Endpoint:** `GET /api/stats/total-comments`

**Description:** Get overall statistics for dashboard (total videos, comments, sentiment breakdown)

**cURL:**
```bash
curl -X GET "http://localhost:8000/api/stats/total-comments" \
  -H "Content-Type: application/json"
```

**Response:**
```json
{
  "total_videos": 10,
  "total_comments": 1250,
  "total_video_likes": 830000,
  "video_likes_counted": 9,
  "total_comment_likes": 6450,
  "sentiment_breakdown": {
    "positive": 750,
    "negative": 250,
    "neutral": 250,
    "overall_avg_compound": 0.42,
    "dominant_sentiment": "positive",
    "positive_percentage": 60.0,
    "negative_percentage": 20.0,
    "neutral_percentage": 20.0
  }
}
```

`total_video_likes` sums the video likes available in public TikTok page metadata; `video_likes_counted` is the number of videos with a retrieved count. `total_comment_likes` sums likes for comments stored in the database.

---

### 8. Get Dashboard Data
**Endpoint:** `GET /api/dashboard`

**Description:** Get all data needed by the dashboard: summary cards, comment trend, sentiment distribution, top topics, and the 10 most recently scraped videos.

**Query Parameters:**
- `days` (optional, default: `30`, range: `1`-`365`) - Number of recent days included in the comment trend.

**cURL:**
```bash
curl -X GET "http://localhost:8000/api/dashboard?days=30"
```

**Response:**
```json
{
  "summary": {
    "total_videos": 2,
    "total_comments": 155,
    "filtered_comments": 155,
    "total_likes": 120000,
    "total_video_likes": 120000,
    "video_likes_counted": 2,
    "total_comment_likes": 435,
    "positive_percentage": 38.7,
    "negative_percentage": 1.3
  },
  "comment_trend": [
    {
      "date": "2026-11-24",
      "comment_count": 155
    }
  ],
  "sentiment_distribution": {
    "positive": { "count": 60, "percentage": 38.7 },
    "neutral": { "count": 93, "percentage": 60.0 },
    "negative": { "count": 2, "percentage": 1.3 }
  },
  "top_topics": [
    { "topic": "baju", "comment_count": 155 }
  ],
  "top_likes": [
    {
      "video_id": "7550301623537454342",
      "topic": "baju",
      "video_url": "https://www.tiktok.com/@creator/video/7550301623537454342",
      "caption": "Contoh caption video",
      "total_like": 90000,
      "scraped_at": "2026-11-24T10:30:45"
    }
  ],
  "recent_videos": [
    {
      "video_id": "7550301623537454342",
      "topic": "baju",
      "comment_count": 146,
      "total_like": 90000,
      "comment_likes_total": 305,
      "sentiment": "neutral",
      "scraped_at": "2026-11-24T10:30:45"
    }
  ]
}
```

`total_comments` is the scraped total from `videos.total_comment`; `filtered_comments` is the number included in analysis from `videos.total_filtered_comment`. Sentiment percentages are based on comments with sentiment data.

`total_video_likes` is the sum of video likes available from public TikTok page metadata; `video_likes_counted` indicates how many videos had a like count available. A video's `total_like` is `null` if TikTok did not provide that metadata during scraping. `total_comment_likes` sums likes for comments stored in the database, so it may cover only filtered comments when keyword filtering is enabled.

`summary.total_likes` is an alias for `summary.total_video_likes`; comment likes remain separately available as `summary.total_comment_likes`.

`top_likes` contains up to five videos ordered by video like count, highest first. Videos without a retrieved like count are excluded.

Before using the updated scraper/API, apply the database migration:
```bash
psql -d tiktokscrapper -f migrate_add_total_like_to_videos.sql
```
Existing video rows will have `total_like = null` until those videos are scraped again. Re-scraping also refreshes like counts for comments already stored in the database.

---

### 9. Playwright Action
**Endpoint:** `POST /api/playwright-action`

**Description:** Execute Playwright actions (open/scroll/reply) in background

**Request Body:**
```json
{
  "action": "open",
  "video_url": "https://www.tiktok.com/@username/video/1234567890",
  "target_comment_text": "Komentar yang dicari",
  "reply_text": "Balasan untuk komentar"
}
```

**cURL (Open Browser):**
```bash
curl -X POST "http://localhost:8000/api/playwright-action" \
  -H "Content-Type: application/json" \
  -d '{
    "action": "open",
    "video_url": "https://www.tiktok.com/@username/video/1234567890"
  }'
```

**cURL (Scroll to Comment):**
```bash
curl -X POST "http://localhost:8000/api/playwright-action" \
  -H "Content-Type: application/json" \
  -d '{
    "action": "scroll",
    "video_url": "https://www.tiktok.com/@username/video/1234567890",
    "target_comment_text": "Target komentar untuk discroll"
  }'
```

**cURL (Reply to Comment):**
```bash
curl -X POST "http://localhost:8000/api/playwright-action" \
  -H "Content-Type: application/json" \
  -d '{
    "action": "reply",
    "video_url": "https://www.tiktok.com/@username/video/1234567890",
    "target_comment_text": "Target komentar untuk dibalas",
    "reply_text": "Ini adalah balasan otomatis"
  }'
```

**Response:**
```json
{
  "status": "running",
  "message": "Playwright action 'open' started in background."
}
```

---

### 10. Auto Reply
**Endpoint:** `POST /api/auto-reply`

**Description:** Run auto-reply process on a TikTok video comment

**Request Body:**
```json
{
  "video_url": "https://www.tiktok.com/@username/video/1234567890",
  "target_comment_text": "Komentar yang ingin dibalas",
  "reply_text": "Balasan otomatis dari AI"
}
```

**cURL:**
```bash
curl -X POST "http://localhost:8000/api/auto-reply" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://www.tiktok.com/@username/video/1234567890",
    "target_comment_text": "Bagus banget!",
    "reply_text": "Terima kasih sudah menonton!"
  }'
```

**Response:**
```json
{
  "status": "running",
  "message": "Auto reply process started in background."
}
```

---

### 11. Scrap Search Flow
**Endpoint:** `POST /api/scrap-search-flow`

**Description:** Scrape TikTok videos based on search query with optional keyword filtering

**Request Body:**
```json
{
  "search": ["hp", "samsung"],
  "max": 20,
  "output": "data",
  "scroll": 5,
  "keywords": ["bagus", "sempurna"]
}
```

**cURL:**
```bash
curl -X POST "http://localhost:8000/api/scrap-search-flow" \
  -H "Content-Type: application/json" \
  -d '{
    "search": ["hp", "samsung"],
    "max": 20,
    "output": "data",
    "scroll": 5,
    "keywords": ["bagus", "bagus banget"]
  }'
```

**Response:**
```json
{
  "status": "searching",
  "message": "Scraping video IDs for search 'hp samsung' started in background.",
  "search_query": "hp samsung",
  "max_videos": 20,
  "output_folder": "data",
  "keywords": ["bagus", "bagus banget"]
}
```

---

### 12. Trend Radar

Trend Radar stores a new video-metric snapshot for each scheduled scan. The scheduler is disabled by default and its schedule/search terms are persisted in the database.

#### Get configuration
**Endpoint:** `GET /api/trend-radar/config`

#### Create or update configuration
**Endpoint:** `PUT /api/trend-radar/config`

`cron_expression` schedules discovery of new videos; `update_cron_expression` schedules refreshes for registered videos. Both use the standard five-field cron format. `timezone` defaults to `Asia/Jakarta`.

```bash
curl -X PUT "http://localhost:8000/api/trend-radar/config" \
  -H "Content-Type: application/json" \
  -d '{
    "enabled": true,
    "cron_expression": "0 */6 * * *",
    "update_cron_expression": "0 * * * *",
    "timezone": "Asia/Jakarta",
    "search_terms": ["baju", "sepatu"],
    "max_videos_per_term": 20,
    "scroll_count": 5
  }'
```

This example discovers videos every six hours and refreshes saved videos every hour. `max_videos_per_term` accepts 1–100 and `scroll_count` accepts 1–20. Setting `enabled` to `false` pauses both schedules without deleting saved data.

#### Discover new videos
**Endpoint:** `POST /api/trend-radar/discover`

Queues a discovery run. It uses Chromium to search the configured terms and saves each video ID for later updates; it does not fetch metrics or comments.

#### Update saved videos
**Endpoint:** `POST /api/trend-radar/update`

Queues an update run for registered video IDs. It refreshes metrics and comments without launching Chromium. At most `max_videos_per_term` registered IDs are updated per term in each run, prioritizing IDs that have not been attempted recently so the list rotates.

#### Run discovery and update together
**Endpoint:** `POST /api/trend-radar/run`

Queues a one-time combined run using the saved search terms, even if the recurring schedules are disabled. This endpoint remains available for compatibility.

#### Get trend changes
**Endpoint:** `GET /api/trend-radar?hours=24&limit=20`

Optional query parameters: `search_term`, `hours` (1–720), and `limit` (1–100). Results include the latest public metrics and deltas against a snapshot at least `hours` earlier. Delta fields are `null` until enough snapshots exist.

#### Get scan history
**Endpoint:** `GET /api/trend-radar/runs?limit=20`

Each run reports its `run_type` (`discovery`, `update`, or `combined`), status (`running`, `completed`, `partial`, or `failed`), counts, and any error summary. Update and combined runs fetch comments and analyze sentiment, then upsert videos, comments, and sentiments into the existing tables.

Before starting the API, apply the schema migration:
```bash
psql -d tiktokscrapper -f migrate_add_trend_radar.sql
psql -d tiktokscrapper -f migrate_separate_trend_radar_jobs.sql
```

Only public-page metrics returned by TikTok are recorded; unavailable metrics remain `null`. Scraping is sequential and should be configured with a reasonable frequency.

#### Optional TikTok browser cookies
If TikTok search requires your own browser session, put your JSON cookie export in `tiktok_cookies.local.json` next to `scrap_search_video_ids_playwright.py`. Cookie values are loaded locally and are not logged. The loader accepts Playwright/Chrome-export cookie arrays and only passes cookies for `tiktok.com` domains. The file is ignored by Git.

PowerShell example:
```powershell
python api.py
```

Do not paste session cookies into chat or commit them to Git. Cookies do not bypass TikTok rate limits or access restrictions.

---

## 🔌 WebSocket Events

### Base WebSocket URL
```
ws://localhost:8000/socket.io/
```

### Connection
**Event:** `connect`

**Authentication:**
```javascript
const socket = io('http://localhost:8000', {
  auth: {
    user_id: 'user_123'
  }
});
```

**Python Example:**
```python
import socketio
import asyncio

sio = socketio.Client()

@sio.event
def connect():
    print('Connected to WebSocket')

sio.connect('http://localhost:8000', 
    auth={'user_id': 'user_123'})
```

---

### 1. Open Video
**Event Name:** `open_video`

**Description:** Open browser and load a TikTok video

**JavaScript Example:**
```javascript
socket.emit('open_video', {
  video_url: 'https://www.tiktok.com/@username/video/1234567890'
}, (response) => {
  console.log('Video opened:', response);
});
```

**Python Example:**
```python
sio.emit('open_video', {
  'video_url': 'https://www.tiktok.com/@username/video/1234567890'
})
```

**Data:**
```json
{
  "video_url": "https://www.tiktok.com/@username/video/1234567890"
}
```

---

### 2. Scroll Comment
**Event Name:** `scroll_comment`

**Description:** Scroll to a specific comment

**JavaScript Example:**
```javascript
socket.emit('scroll_comment', {
  target_comment_text: 'Bagus banget!'
}, (response) => {
  console.log('Scrolled to comment');
});
```

**Python Example:**
```python
sio.emit('scroll_comment', {
  'target_comment_text': 'Bagus banget!'
})
```

**Data:**
```json
{
  "target_comment_text": "Text of the comment to find"
}
```

---

### 3. Reply Comment
**Event Name:** `reply_comment`

**Description:** Reply to a specific comment

**JavaScript Example:**
```javascript
socket.emit('reply_comment', {
  target_comment_text: 'Bagus banget!',
  reply_text: 'Terima kasih! 🙏'
}, (response) => {
  console.log('Reply sent');
});
```

**Python Example:**
```python
sio.emit('reply_comment', {
  'target_comment_text': 'Bagus banget!',
  'reply_text': 'Terima kasih! 🙏'
})
```

**Data:**
```json
{
  "target_comment_text": "Text of the comment to reply",
  "reply_text": "Reply message"
}
```

---

### 4. Close Browser
**Event Name:** `close_browser`

**Description:** Close the browser manually

**JavaScript Example:**
```javascript
socket.emit('close_browser', {}, (response) => {
  console.log('Browser closed');
});
```

**Python Example:**
```python
sio.emit('close_browser', {})
```

---

### 5. Log Event (Listen)
**Event Name:** `log` (Server sends)

**Description:** Server sends log messages for status updates

**JavaScript Example:**
```javascript
socket.on('log', (data) => {
  console.log('Log:', data.msg);
});
```

**Python Example:**
```python
@sio.event
def log(data):
    print('Log:', data['msg'])
```

**Data Structure:**
```json
{
  "msg": "Connected as user_123 (SID updated)"
}
```

---

## 🗄️ Database Connection

**Connection String:**
```
postgres://hellomarket:hellomarketpassword@104.248.98.169:5432/tiktokscrapper
```

**Database Tables:**
- `videos` - Video metadata
- `comments` - Comments with parent-child relationships
- `sentiments` - Sentiment analysis results

---

## 📝 CORS Configuration

**Allowed Origins:** `*` (All origins)

**Allowed Methods:** `GET, POST, PUT, DELETE, OPTIONS`

**Allowed Headers:** `*` (All headers)

---

## 🔐 Authentication

- **REST API:** Dashboard summary endpoints require a bearer token; other endpoints remain open
- **WebSocket:** Requires `user_id` in auth object during connection

---

## ⚠️ Error Handling

**HTTP Error Responses:**

**404 - Not Found:**
```json
{
  "detail": "Video not found"
}
```

**500 - Server Error:**
```json
{
  "detail": "Error message describing the issue"
}
```

---

## 🚀 Running the Server

**Start REST API:**
```bash
python -m uvicorn api:app --host 0.0.0.0 --port 8000
```

**Start WebSocket Server:**
```bash
python -m uvicorn playwright_ws_server:app --host 0.0.0.0 --port 8000 --reload
```

---

## 📊 Status Codes

| Code | Description |
|------|-------------|
| 200  | OK - Request successful |
| 201  | Created - Resource created |
| 400  | Bad Request - Invalid parameters |
| 404  | Not Found - Resource not found |
| 500  | Internal Server Error |

---

## 💡 Example Use Cases

### Use Case 1: Get sentiment analysis for a video
```bash
# Get video detail
curl -X GET "http://localhost:8000/api/videos/7550301623537454342"

# Get sentiment stats
curl -X GET "http://localhost:8000/api/videos/7550301623537454342/sentiment-stats"

# Get all comments with sentiment
curl -X GET "http://localhost:8000/api/videos/7550301623537454342/comments?include_sentiment=true"
```

### Use Case 2: Scrape videos and get dashboard stats
```bash
# Start scraping
curl -X POST "http://localhost:8000/api/scrap-search-flow" \
  -H "Content-Type: application/json" \
  -d '{
    "search": ["hp samsung"],
    "max": 20,
    "output": "data",
    "scroll": 5
  }'

# Get overall stats
curl -X GET "http://localhost:8000/api/stats/total-comments"
```

### Use Case 3: Auto-reply to comments (WebSocket)
```javascript
const socket = io('http://localhost:8000', {
  auth: { user_id: 'my_account_123' }
});

socket.on('connect', () => {
  console.log('Connected');
  
  // Open video
  socket.emit('open_video', {
    video_url: 'https://www.tiktok.com/@username/video/1234567890'
  });
  
  // Wait then scroll to comment
  setTimeout(() => {
    socket.emit('scroll_comment', {
      target_comment_text: 'Bagus!'
    });
  }, 3000);
  
  // Reply to comment
  setTimeout(() => {
    socket.emit('reply_comment', {
      target_comment_text: 'Bagus!',
      reply_text: 'Terima kasih bro! 🙏'
    });
  }, 5000);
});

socket.on('log', (data) => {
  console.log(data.msg);
});
```

---


---

## 👤 Users Bot CRUD

### Create UserBot
**Endpoint:** `POST /api/users-bot`

**Description:** Create a new users_bot record

**cURL:**
```bash
curl -X POST "http://localhost:8000/api/users-bot" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "bot1",
    "email": "bot1@email.com",
    "status": "active",
    "connection_status": "connected",
    "captcha_status": "clear",
    "cookies": {"sessionid": "abc123"},
    "description": "Bot utama",
    "default_prompt_ai": "Halo, ada yang bisa saya bantu?",
    "default_answer": "Silakan ulangi pertanyaan."
  }'
```

### Get All UsersBot
**Endpoint:** `GET /api/users-bot`

**Description:** Get all users_bot records

**cURL:**
```bash
curl -X GET "http://localhost:8000/api/users-bot" -H "Content-Type: application/json"
```

### Get UserBot by ID
**Endpoint:** `GET /api/users-bot/{user_id}`

**Description:** Get a single users_bot record by ID

**cURL:**
```bash
curl -X GET "http://localhost:8000/api/users-bot/1" -H "Content-Type: application/json"
```

### Update UserBot
**Endpoint:** `PUT /api/users-bot/{user_id}`

**Description:** Update a users_bot record by ID

**cURL:**
```bash
curl -X PUT "http://localhost:8000/api/users-bot/1" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "bot1",
    "email": "bot1@email.com",
    "status": "inactive",
    "connection_status": "disconnected",
    "captcha_status": "pending",
    "cookies": {"sessionid": "def456"},
    "description": "Bot sudah tidak aktif",
    "default_prompt_ai": "Ada pertanyaan lain?",
    "default_answer": "Maaf, saya tidak mengerti."
  }'
```

### Delete UserBot
**Endpoint:** `DELETE /api/users-bot/{user_id}`

**Description:** Delete a users_bot record by ID

**cURL:**
```bash
curl -X DELETE "http://localhost:8000/api/users-bot/1"
```

**Last Updated:** February 17, 2026

**cURL:**
```bash
curl -X POST http://localhost:8000/api/trigger-auto-reply \
-H "Content-Type: application/json" \
-d "{
    \"video_id\":\"7547974918852447504\",\"video_url\":\"https://tiktok.com/@/video/7547974918852447504\",\"user_id\":1
  }"
```
**cURL:**
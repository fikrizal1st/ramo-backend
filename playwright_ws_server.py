import sys
if sys.platform.startswith("win"):
    import asyncio
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import socketio
from tiktokautoreply.playwright_modular import (
    open_browser_and_page,
    scroll_to_target_comment,
    auto_reply_on_comment
)

sio = socketio.AsyncServer(async_mode='asgi', cors_allowed_origins='*')
app = socketio.ASGIApp(sio)

# ===============================
# GLOBAL STORAGE
# ===============================

user_sessions = {}     # user_id -> sid
sid_to_user = {}       # sid -> user_id
browser_state = {}     # user_id -> browser data


# ===============================
# CONNECT
# ===============================

@sio.event
async def connect(sid, environ, auth):
    if not auth or "user_id" not in auth:
        return False  # reject connection

    user_id = auth["user_id"]

    print(f"[CONNECT] user_id={user_id} sid={sid}")

    # update mapping
    user_sessions[user_id] = sid
    sid_to_user[sid] = user_id

    # if first time user → create browser slot
    if user_id not in browser_state:
        browser_state[user_id] = {
            "playwright": None,
            "browser": None,
            "context": None,
            "page": None,
            "video_url": None
        }

    await sio.emit("log", {
        "msg": f"Connected as {user_id} (SID updated)"
    }, to=sid)


# ===============================
# DISCONNECT
# ===============================

@sio.event
async def disconnect(sid):
    user_id = sid_to_user.get(sid)

    print(f"[DISCONNECT] sid={sid}")

    if user_id:
        # HAPUS SID saja
        sid_to_user.pop(sid, None)

        # Jangan hapus browser_state
        # Jangan hapus user_sessions
        # Agar reconnect tetap pakai browser lama


# ===============================
# OPEN VIDEO
# ===============================

@sio.event
async def open_video(sid, data):
    user_id = sid_to_user.get(sid)
    if not user_id:
        return

    state = browser_state[user_id]
    video_url = data.get("video_url")

    if not video_url:
        await sio.emit("log", {"msg": "video_url required"}, to=sid)
        return

    if state["browser"] and state["video_url"] == video_url:
        await sio.emit("log", {"msg": "Browser already open with same URL"}, to=sid)
        return

    # Close old browser if exists
    if state["browser"]:
        await state["browser"].close()
        if state["playwright"]:
            await state["playwright"].stop()

    await sio.emit("log", {"msg": "Opening browser..."}, to=sid)

    playwright, browser, context, page = await open_browser_and_page(video_url)

    state["playwright"] = playwright
    state["browser"] = browser
    state["context"] = context
    state["page"] = page
    state["video_url"] = video_url

    await sio.emit("log", {"msg": f"Browser opened for {video_url}"}, to=sid)


# ===============================
# SCROLL COMMENT
# ===============================

@sio.event
async def scroll_comment(sid, data):
    user_id = sid_to_user.get(sid)
    if not user_id:
        return

    state = browser_state[user_id]
    page = state["page"]

    if not page:
        await sio.emit("log", {"msg": "No browser open"}, to=sid)
        return

    target = data.get("target_comment_text")

    el = await scroll_to_target_comment(page, target)

    if el:
        await sio.emit("log", {"msg": f"Scrolled to: {target}"}, to=sid)
    else:
        await sio.emit("log", {"msg": "Comment not found"}, to=sid)


# ===============================
# REPLY COMMENT
# ===============================

@sio.event
async def reply_comment(sid, data):
    user_id = sid_to_user.get(sid)
    if not user_id:
        return

    state = browser_state[user_id]
    page = state["page"]

    if not page:
        await sio.emit("log", {"msg": "No browser open"}, to=sid)
        return

    target = data.get("target_comment_text")
    reply_text = data.get("reply_text")

    el = await scroll_to_target_comment(page, target)

    if not el:
        await sio.emit("log", {"msg": "Comment not found"}, to=sid)
        return

    await auto_reply_on_comment(page, el, reply_text)

    await sio.emit("log", {"msg": f"Replied to: {target}"}, to=sid)


# ===============================
# CLOSE BROWSER (MANUAL ONLY)
# ===============================

@sio.event
async def close_browser(sid):
    user_id = sid_to_user.get(sid)
    if not user_id:
        return

    state = browser_state[user_id]

    if state["browser"]:
        await state["browser"].close()
    if state["playwright"]:
        await state["playwright"].stop()

    browser_state[user_id] = {
        "playwright": None,
        "browser": None,
        "context": None,
        "page": None,
        "video_url": None
    }

    await sio.emit("log", {"msg": "Browser closed"}, to=sid)


# ===============================
# RUN SERVER
# ===============================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("playwright_ws_server:app", host="0.0.0.0", port=8000, reload=True)

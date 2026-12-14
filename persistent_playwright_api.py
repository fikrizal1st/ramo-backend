import asyncio
import sys
if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional
import os
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), 'tiktokautoreply'))
from tiktokautoreply.playwright_modular import open_browser_and_page, scroll_to_target_comment, auto_reply_on_comment

app = FastAPI(title="TikTok Persistent Playwright API")

# Global state
browser_state = {
    "playwright": None,
    "browser": None,
    "context": None,
    "page": None,
    "video_url": None
}

class OpenRequest(BaseModel):
    video_url: str

class ScrollRequest(BaseModel):
    target_comment_text: str

class ReplyRequest(BaseModel):
    target_comment_text: str
    reply_text: str

@app.post("/api/persistent/open")
async def persistent_open(req: OpenRequest):
    if browser_state["browser"]:
        return {"status": "already_open", "message": "Browser already open. Close first before opening new video."}
    playwright, browser, context, page = await open_browser_and_page(req.video_url)
    browser_state["playwright"] = playwright
    browser_state["browser"] = browser
    browser_state["context"] = context
    browser_state["page"] = page
    browser_state["video_url"] = req.video_url
    return {"status": "opened", "message": f"Browser opened for {req.video_url}"}

@app.post("/api/persistent/scroll")
async def persistent_scroll(req: ScrollRequest):
    page = browser_state["page"]
    if not page:
        raise HTTPException(status_code=400, detail="No browser/page open. Call /api/persistent/open first.")
    el = await scroll_to_target_comment(page, req.target_comment_text)
    if el:
        return {"status": "scrolled", "message": f"Scrolled to comment: {req.target_comment_text}"}
    return {"status": "not_found", "message": "Target comment not found."}

@app.post("/api/persistent/reply")
async def persistent_reply(req: ReplyRequest):
    page = browser_state["page"]
    if not page:
        raise HTTPException(status_code=400, detail="No browser/page open. Call /api/persistent/open first.")
    el = await scroll_to_target_comment(page, req.target_comment_text)
    if not el:
        return {"status": "not_found", "message": "Target comment not found."}
    await auto_reply_on_comment(page, el, req.reply_text)
    return {"status": "replied", "message": f"Replied to comment: {req.target_comment_text}"}

@app.post("/api/persistent/close")
async def persistent_close():
    if browser_state["browser"]:
        await browser_state["browser"].close()
    if browser_state["playwright"]:
        await browser_state["playwright"].stop()
    for k in browser_state:
        browser_state[k] = None
    return {"status": "closed", "message": "Browser closed."}

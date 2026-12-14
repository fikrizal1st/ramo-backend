import json
import re

import requests
from loguru import logger


def fetch_video_metrics(video_id):
    """Fetch available public video metrics from TikTok's hydrated page data."""
    url = f"https://www.tiktok.com/@/video/{video_id}"
    try:
        response = requests.get(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
                "Referer": "https://www.tiktok.com/",
            },
            timeout=15,
        )
        response.raise_for_status()
        match = re.search(
            r'<script[^>]+id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>',
            response.text,
            re.DOTALL,
        )
        if not match:
            raise ValueError("TikTok page did not contain hydrated video data")

        page_data = json.loads(match.group(1))
        if not isinstance(page_data, dict):
            raise ValueError("TikTok page metadata had an unexpected format")
        scope = page_data.get("__DEFAULT_SCOPE__", {})
        detail = scope.get("webapp.video-detail", {}) if isinstance(scope, dict) else {}
        item_info = detail.get("itemInfo", {}) if isinstance(detail, dict) else {}
        item = item_info.get("itemStruct", {}) if isinstance(item_info, dict) else {}
        if not isinstance(item, dict) or str(item.get("id")) != str(video_id):
            raise ValueError("TikTok page did not contain the requested video")

        stats = item.get("stats", {})
        if not isinstance(stats, dict):
            raise ValueError("TikTok page did not contain video statistics")
        metrics = {
            "view_count": stats.get("playCount"),
            "like_count": stats.get("diggCount"),
            "comment_count": stats.get("commentCount"),
            "share_count": stats.get("shareCount"),
            "save_count": stats.get("collectCount"),
        }
        if all(value is None for value in metrics.values()):
            raise ValueError("TikTok page did not contain video metrics")
        result = {
            key: int(value) if value is not None else None
            for key, value in metrics.items()
        }
        result["caption"] = item.get("desc")
        result["video_url"] = url
        return result
    except (requests.RequestException, ValueError, TypeError) as e:
        logger.warning(f"Could not retrieve TikTok video metrics for {video_id}: {e}")
        return None


def fetch_video_like_count(video_id):
    """Fetch the public video like count, if it is available."""
    metrics = fetch_video_metrics(video_id)
    return metrics["like_count"] if metrics else None

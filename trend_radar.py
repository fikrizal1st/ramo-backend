import asyncio
import json
import threading
from typing import List

from apscheduler.jobstores.base import JobLookupError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from loguru import logger
from pydantic import BaseModel, Field
from psycopg2.extras import RealDictCursor

from db_utils import (
    flatten_comments_with_replies,
    get_connection,
    insert_video_and_comments,
)
from scrap_search_video_ids_playwright import collect_video_ids
from sentiment_utils import add_sentiment_recursive
from tiktokcomment import TiktokComment
from tiktokcomment.video_metadata import fetch_video_metrics


router = APIRouter()
scheduler = AsyncIOScheduler()
_scan_lock = threading.Lock()
_ADVISORY_LOCK_KEY = 731942681
_DISCOVERY_JOB_ID = "trend-radar-discovery"
_UPDATE_JOB_ID = "trend-radar-update"


class TrendRadarConfigRequest(BaseModel):
    enabled: bool = False
    cron_expression: str = "0 */6 * * *"
    update_cron_expression: str = "0 * * * *"
    timezone: str = "Asia/Jakarta"
    search_terms: List[str] = Field(default_factory=list)
    max_videos_per_term: int = Field(default=20, ge=1, le=100)
    scroll_count: int = Field(default=5, ge=1, le=20)


def _default_config():
    return {
        "enabled": False,
        "cron_expression": "0 */6 * * *",
        "update_cron_expression": "0 * * * *",
        "timezone": "Asia/Jakarta",
        "search_terms": [],
        "max_videos_per_term": 20,
        "scroll_count": 5,
    }


def _read_config():
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM trend_radar_config WHERE id = 1")
            config = cur.fetchone()
            return dict(config) if config else None
    finally:
        conn.close()


def _validate_config(config):
    terms = []
    seen = set()
    for term in config["search_terms"]:
        if not isinstance(term, str):
            raise HTTPException(status_code=422, detail="search_terms harus berisi teks")
        term = term.strip()
        if not term:
            continue
        if len(term) > 100:
            raise HTTPException(status_code=422, detail="Setiap search term maksimal 100 karakter")
        if term.casefold() not in seen:
            terms.append(term)
            seen.add(term.casefold())

    if config["enabled"] and not terms:
        raise HTTPException(
            status_code=422,
            detail="search_terms wajib diisi jika Trend Radar diaktifkan",
        )
    config["search_terms"] = terms
    try:
        discovery_trigger = CronTrigger.from_crontab(
            config["cron_expression"],
            timezone=config["timezone"],
        )
    except (ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Konfigurasi cron discovery tidak valid: {exc}",
        )
    try:
        update_trigger = CronTrigger.from_crontab(
            config["update_cron_expression"],
            timezone=config["timezone"],
        )
    except (ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Konfigurasi cron update tidak valid: {exc}",
        )
    return discovery_trigger, update_trigger


def _apply_schedule(config, triggers):
    if not scheduler.running:
        return
    for job_id in (_DISCOVERY_JOB_ID, _UPDATE_JOB_ID):
        try:
            scheduler.remove_job(job_id)
        except JobLookupError:
            pass
    if config["enabled"]:
        for job_id, job, trigger in (
            (_DISCOVERY_JOB_ID, run_scheduled_discovery, triggers[0]),
            (_UPDATE_JOB_ID, run_scheduled_update, triggers[1]),
        ):
            scheduler.add_job(
                job,
                trigger=trigger,
                id=job_id,
                replace_existing=True,
                max_instances=1,
                coalesce=True,
                misfire_grace_time=300,
            )


async def start_scheduler():
    if not scheduler.running:
        scheduler.start()
    config = _read_config()
    if config:
        triggers = _validate_config(config)
        _apply_schedule(config, triggers)


async def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)


def _create_run(search_term, run_type):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO trend_scan_runs (search_term, run_type)
                    VALUES (%s, %s)
                    RETURNING id
                    """,
                    (search_term, run_type),
                )
                return cur.fetchone()[0]
    finally:
        conn.close()


def _finish_run(
    run_id,
    status,
    videos_found,
    snapshots_saved,
    comments_processed,
    error_message=None,
):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE trend_scan_runs
                    SET completed_at = CURRENT_TIMESTAMP,
                        status = %s,
                        videos_found = %s,
                        snapshots_saved = %s,
                        comments_processed = %s,
                        error_message = %s
                    WHERE id = %s
                    """,
                    (
                        status,
                        videos_found,
                        snapshots_saved,
                        comments_processed,
                        error_message,
                        run_id,
                    ),
                )
    finally:
        conn.close()


def _save_snapshot(run_id, video_id, metrics):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO video_trend_snapshots (
                        run_id, video_id, video_url, caption,
                        view_count, like_count, comment_count, share_count, save_count
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (run_id, video_id) DO NOTHING
                    """,
                    (
                        run_id,
                        video_id,
                        metrics.get("video_url"),
                        metrics.get("caption"),
                        metrics.get("view_count"),
                        metrics.get("like_count"),
                        metrics.get("comment_count"),
                        metrics.get("share_count"),
                        metrics.get("save_count"),
                    ),
                )
                return cur.rowcount > 0
    finally:
        conn.close()


def _scrape_and_save_comments(video_id, search_term, metrics):
    comments_data = dict(TiktokComment()(aweme_id=video_id).dict)
    raw_comments = comments_data.get("comments")
    if not isinstance(raw_comments, list):
        raise ValueError(f"Comment response is invalid for video {video_id}")

    comments = [add_sentiment_recursive(comment) for comment in raw_comments]
    metrics = metrics or {}
    insert_video_and_comments(
        {
            "video_id": video_id,
            "caption": metrics.get("caption") or comments_data.get("caption"),
            "video_url": metrics.get("video_url") or comments_data.get("video_url"),
            "total_like": metrics.get("like_count"),
            "search": search_term,
            "keywords": [],
            "total_comment": len(comments),
            "total_filtered_comment": len(comments),
        },
        comments,
    )
    return len(flatten_comments_with_replies(comments))


def _store_discovered_video_ids(search_term, video_ids):
    if not video_ids:
        return
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO trend_radar_videos (search_term, video_id)
                    VALUES (%s, %s)
                    ON CONFLICT (search_term, video_id) DO UPDATE
                    SET last_seen_at = CURRENT_TIMESTAMP
                    """,
                    [(search_term, video_id) for video_id in video_ids],
                )
    finally:
        conn.close()


def _get_registered_video_ids(search_term, limit):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT video_id
                FROM trend_radar_videos
                WHERE search_term = %s
                ORDER BY last_update_attempt_at ASC NULLS FIRST,
                         last_seen_at DESC, video_id
                LIMIT %s
                """,
                (search_term, limit),
            )
            return [row[0] for row in cur.fetchall()]
    finally:
        conn.close()


def _mark_video_update_attempted(search_term, video_id):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE trend_radar_videos
                    SET last_update_attempt_at = CURRENT_TIMESTAMP
                    WHERE search_term = %s AND video_id = %s
                    """,
                    (search_term, video_id),
                )
    finally:
        conn.close()


def _run_operation(config, operation):
    if operation not in {"discovery", "update", "combined"}:
        raise ValueError(f"Unsupported Trend Radar operation: {operation}")
    _scan_lock.acquire()
    lock_conn = None
    advisory_lock_acquired = False
    try:
        lock_conn = get_connection()
        lock_conn.autocommit = True
        with lock_conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(%s)", (_ADVISORY_LOCK_KEY,))
            advisory_lock_acquired = True

        for search_term in config["search_terms"]:
            run_id = _create_run(search_term, operation)
            videos_found = 0
            snapshots_saved = 0
            comments_processed = 0
            failures = 0
            status = "completed"
            error_message = None
            try:
                if operation in {"discovery", "combined"}:
                    discovered_video_ids = asyncio.run(
                        collect_video_ids(
                            search_term,
                            config["scroll_count"],
                            config["max_videos_per_term"],
                        )
                    )
                    discovered_video_ids = list(dict.fromkeys(discovered_video_ids))
                    videos_found = len(discovered_video_ids)
                    _store_discovered_video_ids(search_term, discovered_video_ids)

                if operation == "discovery":
                    video_ids = []
                elif operation == "combined":
                    video_ids = discovered_video_ids
                else:
                    video_ids = _get_registered_video_ids(
                        search_term,
                        config["max_videos_per_term"],
                    )
                    videos_found = len(video_ids)

                for video_id in video_ids:
                    try:
                        metrics = fetch_video_metrics(video_id)
                        if metrics is None:
                            failures += 1
                        else:
                            try:
                                if _save_snapshot(run_id, video_id, metrics):
                                    snapshots_saved += 1
                            except Exception:
                                failures += 1
                                logger.exception(
                                    f"Could not save Trend Radar metrics for video {video_id}"
                                )

                        try:
                            comments_processed += _scrape_and_save_comments(
                                video_id,
                                search_term,
                                metrics,
                            )
                        except Exception:
                            failures += 1
                            logger.exception(
                                f"Could not scrape or save comments for video {video_id}"
                            )
                    finally:
                        if operation != "discovery":
                            try:
                                _mark_video_update_attempted(search_term, video_id)
                            except Exception:
                                failures += 1
                                logger.exception(
                                    f"Could not record update attempt for video {video_id}"
                                )
                if failures:
                    status = (
                        "partial"
                        if snapshots_saved or comments_processed
                        else "failed"
                    )
                    error_message = (
                        f"{failures} operasi gagal dari {videos_found} video."
                    )
            except Exception as exc:
                status = (
                    "partial"
                    if snapshots_saved or comments_processed
                    else "failed"
                )
                error_message = f"{type(exc).__name__}: {exc}"[:1000]
                logger.exception(f"Trend Radar scan failed for '{search_term}'")
            finally:
                _finish_run(
                    run_id,
                    status,
                    videos_found,
                    snapshots_saved,
                    comments_processed,
                    error_message,
                )
    finally:
        if lock_conn:
            try:
                if advisory_lock_acquired:
                    with lock_conn.cursor() as cur:
                        cur.execute("SELECT pg_advisory_unlock(%s)", (_ADVISORY_LOCK_KEY,))
            finally:
                lock_conn.close()
        _scan_lock.release()


def _run_discovery(config):
    _run_operation(config, "discovery")


def _run_update(config):
    _run_operation(config, "update")


def _run_combined_scan(config):
    _run_operation(config, "combined")


def run_scheduled_discovery():
    config = _read_config()
    if config and config["enabled"] and config["search_terms"]:
        _run_discovery(config)


def run_scheduled_update():
    config = _read_config()
    if config and config["enabled"] and config["search_terms"]:
        _run_update(config)


@router.get("/api/trend-radar/config")
def get_trend_radar_config():
    return _read_config() or _default_config()


@router.put("/api/trend-radar/config")
def update_trend_radar_config(request: TrendRadarConfigRequest):
    config = request.dict()
    triggers = _validate_config(config)
    conn = get_connection()
    try:
        with conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO trend_radar_config (
                        id, enabled, cron_expression, update_cron_expression,
                        timezone, search_terms, max_videos_per_term, scroll_count,
                        updated_at
                    )
                    VALUES (1, %s, %s, %s, %s, %s::jsonb, %s, %s, CURRENT_TIMESTAMP)
                    ON CONFLICT (id) DO UPDATE SET
                        enabled = EXCLUDED.enabled,
                        cron_expression = EXCLUDED.cron_expression,
                        update_cron_expression = EXCLUDED.update_cron_expression,
                        timezone = EXCLUDED.timezone,
                        search_terms = EXCLUDED.search_terms,
                        max_videos_per_term = EXCLUDED.max_videos_per_term,
                        scroll_count = EXCLUDED.scroll_count,
                        updated_at = CURRENT_TIMESTAMP
                    RETURNING *
                    """,
                    (
                        config["enabled"],
                        config["cron_expression"],
                        config["update_cron_expression"],
                        config["timezone"],
                        json.dumps(config["search_terms"]),
                        config["max_videos_per_term"],
                        config["scroll_count"],
                    ),
                )
                saved_config = dict(cur.fetchone())
    finally:
        conn.close()
    _apply_schedule(saved_config, triggers)
    return saved_config


@router.post("/api/trend-radar/run", status_code=202)
def run_trend_radar_now(background_tasks: BackgroundTasks):
    config = _read_config()
    if not config or not config["search_terms"]:
        raise HTTPException(
            status_code=409,
            detail="Atur search_terms sebelum menjalankan Trend Radar",
        )
    background_tasks.add_task(_run_combined_scan, config)
    return {
        "status": "queued",
        "operation": "combined",
        "search_terms": config["search_terms"],
    }


@router.post("/api/trend-radar/discover", status_code=202)
def discover_trend_radar_videos(background_tasks: BackgroundTasks):
    config = _read_config()
    if not config or not config["search_terms"]:
        raise HTTPException(
            status_code=409,
            detail="Atur search_terms sebelum menjalankan discovery Trend Radar",
        )
    background_tasks.add_task(_run_discovery, config)
    return {
        "status": "queued",
        "operation": "discovery",
        "search_terms": config["search_terms"],
    }


@router.post("/api/trend-radar/update", status_code=202)
def update_trend_radar_videos(background_tasks: BackgroundTasks):
    config = _read_config()
    if not config or not config["search_terms"]:
        raise HTTPException(
            status_code=409,
            detail="Atur search_terms sebelum menjalankan update Trend Radar",
        )
    background_tasks.add_task(_run_update, config)
    return {
        "status": "queued",
        "operation": "update",
        "search_terms": config["search_terms"],
    }


@router.get("/api/trend-radar/runs")
def get_trend_radar_runs(
    search_term: str = Query(None, min_length=1, max_length=100),
    limit: int = Query(20, ge=1, le=100),
):
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, search_term, run_type, started_at, completed_at, status,
                       videos_found, snapshots_saved, comments_processed, error_message
                FROM trend_scan_runs
                WHERE (%s IS NULL OR search_term = %s)
                ORDER BY started_at DESC
                LIMIT %s
                """,
                (search_term, search_term, limit),
            )
            return cur.fetchall()
    finally:
        conn.close()


@router.get("/api/trend-radar")
def get_trend_radar(
    search_term: str = Query(None, min_length=1, max_length=100),
    hours: int = Query(24, ge=1, le=720),
    limit: int = Query(20, ge=1, le=100),
):
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                WITH latest AS (
                    SELECT DISTINCT ON (r.search_term, s.video_id)
                        r.search_term, s.video_id, s.video_url, s.caption,
                        s.captured_at, s.view_count, s.like_count,
                        s.comment_count, s.share_count, s.save_count
                    FROM video_trend_snapshots s
                    JOIN trend_scan_runs r ON r.id = s.run_id
                    WHERE (%s IS NULL OR r.search_term = %s)
                    ORDER BY r.search_term, s.video_id, s.captured_at DESC
                ),
                baseline AS (
                    SELECT DISTINCT ON (l.search_term, l.video_id)
                        l.search_term, l.video_id, s.captured_at AS baseline_at,
                        s.view_count AS baseline_views,
                        s.like_count AS baseline_likes,
                        s.comment_count AS baseline_comments,
                        s.share_count AS baseline_shares
                    FROM latest l
                    JOIN video_trend_snapshots s ON s.video_id = l.video_id
                    JOIN trend_scan_runs r ON r.id = s.run_id
                        AND r.search_term = l.search_term
                    WHERE s.captured_at <= l.captured_at - (%s * INTERVAL '1 hour')
                    ORDER BY l.search_term, l.video_id, s.captured_at DESC
                )
                SELECT
                    l.*,
                    b.baseline_at,
                    EXTRACT(EPOCH FROM (l.captured_at - b.baseline_at)) / 3600.0
                        AS elapsed_hours,
                    l.view_count - b.baseline_views AS view_delta,
                    l.like_count - b.baseline_likes AS like_delta,
                    l.comment_count - b.baseline_comments AS comment_delta,
                    l.share_count - b.baseline_shares AS share_delta
                FROM latest l
                LEFT JOIN baseline b
                    ON b.search_term = l.search_term AND b.video_id = l.video_id
                ORDER BY view_delta DESC NULLS LAST,
                         like_delta DESC NULLS LAST,
                         l.captured_at DESC
                LIMIT %s
                """,
                (search_term, search_term, hours, limit),
            )
            results = []
            metric_names = (
                "view_count",
                "like_count",
                "comment_count",
                "share_count",
                "save_count",
            )
            delta_names = (
                ("views", "view_delta"),
                ("likes", "like_delta"),
                ("comments", "comment_delta"),
                ("shares", "share_delta"),
            )
            for row in cur.fetchall():
                results.append({
                    "search_term": row["search_term"],
                    "video_id": row["video_id"],
                    "video_url": row["video_url"],
                    "caption": row["caption"],
                    "captured_at": row["captured_at"],
                    "metrics": {name: row[name] for name in metric_names},
                    "baseline_at": row["baseline_at"],
                    "elapsed_hours": float(row["elapsed_hours"])
                    if row["elapsed_hours"] is not None else None,
                    "deltas": {
                        label: row[column]
                        for label, column in delta_names
                    },
                })
            return {"hours": hours, "count": len(results), "items": results}
    finally:
        conn.close()

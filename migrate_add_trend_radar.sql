CREATE TABLE IF NOT EXISTS trend_radar_config (
    id SMALLINT PRIMARY KEY CHECK (id = 1),
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    cron_expression TEXT NOT NULL DEFAULT '0 */6 * * *',
    timezone TEXT NOT NULL DEFAULT 'Asia/Jakarta',
    search_terms JSONB NOT NULL DEFAULT '[]'::jsonb,
    max_videos_per_term INTEGER NOT NULL DEFAULT 20,
    scroll_count INTEGER NOT NULL DEFAULT 5,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO trend_radar_config (id)
VALUES (1)
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS trend_scan_runs (
    id BIGSERIAL PRIMARY KEY,
    search_term TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'running'
        CHECK (status IN ('running', 'completed', 'partial', 'failed')),
    videos_found INTEGER NOT NULL DEFAULT 0,
    snapshots_saved INTEGER NOT NULL DEFAULT 0,
    comments_processed INTEGER NOT NULL DEFAULT 0,
    error_message TEXT
);

ALTER TABLE trend_scan_runs
    ADD COLUMN IF NOT EXISTS comments_processed INTEGER NOT NULL DEFAULT 0;

CREATE INDEX IF NOT EXISTS idx_trend_scan_runs_term_started
    ON trend_scan_runs (search_term, started_at DESC);

CREATE TABLE IF NOT EXISTS video_trend_snapshots (
    id BIGSERIAL PRIMARY KEY,
    run_id BIGINT NOT NULL REFERENCES trend_scan_runs(id) ON DELETE CASCADE,
    video_id TEXT NOT NULL,
    video_url TEXT,
    caption TEXT,
    captured_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    view_count BIGINT CHECK (view_count IS NULL OR view_count >= 0),
    like_count BIGINT CHECK (like_count IS NULL OR like_count >= 0),
    comment_count BIGINT CHECK (comment_count IS NULL OR comment_count >= 0),
    share_count BIGINT CHECK (share_count IS NULL OR share_count >= 0),
    save_count BIGINT CHECK (save_count IS NULL OR save_count >= 0),
    UNIQUE (run_id, video_id)
);

CREATE INDEX IF NOT EXISTS idx_video_trend_snapshots_video_captured
    ON video_trend_snapshots (video_id, captured_at DESC);

CREATE INDEX IF NOT EXISTS idx_video_trend_snapshots_captured
    ON video_trend_snapshots (captured_at DESC);

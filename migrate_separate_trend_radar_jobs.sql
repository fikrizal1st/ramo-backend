ALTER TABLE trend_radar_config
    ADD COLUMN IF NOT EXISTS update_cron_expression TEXT NOT NULL DEFAULT '0 * * * *';

ALTER TABLE trend_scan_runs
    ADD COLUMN IF NOT EXISTS run_type TEXT NOT NULL DEFAULT 'combined';

CREATE TABLE IF NOT EXISTS trend_radar_videos (
    search_term TEXT NOT NULL,
    video_id TEXT NOT NULL,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_update_attempt_at TIMESTAMPTZ,
    PRIMARY KEY (search_term, video_id)
);

ALTER TABLE trend_radar_videos
    ADD COLUMN IF NOT EXISTS last_update_attempt_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_trend_radar_videos_search_seen
    ON trend_radar_videos (search_term, last_seen_at DESC);

INSERT INTO trend_radar_videos (
    search_term, video_id, first_seen_at, last_seen_at
)
SELECT r.search_term, s.video_id, MIN(s.captured_at), MAX(s.captured_at)
FROM video_trend_snapshots s
JOIN trend_scan_runs r ON r.id = s.run_id
GROUP BY r.search_term, s.video_id
ON CONFLICT (search_term, video_id) DO NOTHING;

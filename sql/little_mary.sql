-- Little Mary 7-day challenge schema (idempotent).
-- Run once in Supabase SQL editor after sql/schema.sql.

CREATE TABLE IF NOT EXISTS mary_users (
    user_id BIGINT PRIMARY KEY,
    username TEXT,
    display_name TEXT,
    preferred_name TEXT,
    lang TEXT DEFAULT 'vi',
    onboarding_step INT DEFAULT 0,
    bottleneck TEXT,
    reminder_hour INT,
    dm_started BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS mary_user_ai (
    user_id BIGINT PRIMARY KEY,
    api_key TEXT,
    enabled BOOLEAN DEFAULT TRUE,
    model TEXT,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS mary_campaigns (
    id BIGSERIAL PRIMARY KEY,
    group_chat_id BIGINT NOT NULL UNIQUE,
    group_title TEXT,
    group_link TEXT,
    start_date DATE,
    status TEXT DEFAULT 'sandbox',
    closed BOOLEAN DEFAULT FALSE,
    created_by BIGINT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS mary_members (
    campaign_id BIGINT NOT NULL REFERENCES mary_campaigns(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    joined_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (campaign_id, user_id)
);

CREATE TABLE IF NOT EXISTS mary_messages (
    id BIGSERIAL PRIMARY KEY,
    campaign_id BIGINT NOT NULL REFERENCES mary_campaigns(id) ON DELETE CASCADE,
    chat_id BIGINT NOT NULL,
    message_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    reply_to_user_id BIGINT,
    text TEXT,
    sent_at TIMESTAMPTZ DEFAULT NOW(),
    day_date DATE NOT NULL,
    practice_day DATE,
    processed BOOLEAN DEFAULT FALSE,
    processed_at TIMESTAMPTZ,
    score INT DEFAULT 0,
    kinds JSONB DEFAULT '[]'::jsonb,
    flags JSONB DEFAULT '{}'::jsonb,
    status TEXT,
    evidence TEXT,
    UNIQUE (chat_id, message_id)
);

CREATE TABLE IF NOT EXISTS mary_plans (
    id BIGSERIAL PRIMARY KEY,
    campaign_id BIGINT NOT NULL REFERENCES mary_campaigns(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    plan_date DATE NOT NULL,
    mode TEXT NOT NULL,
    text TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (campaign_id, user_id, plan_date)
);

CREATE TABLE IF NOT EXISTS mary_points (
    id BIGSERIAL PRIMARY KEY,
    campaign_id BIGINT NOT NULL REFERENCES mary_campaigns(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    day_date DATE NOT NULL,
    message_id BIGINT REFERENCES mary_messages(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    points INT NOT NULL,
    reason TEXT,
    late BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (campaign_id, user_id, day_date, message_id, kind)
);

CREATE UNIQUE INDEX IF NOT EXISTS mary_one_practice_per_day
    ON mary_points (campaign_id, user_id, day_date)
    WHERE kind IN ('practice_on_time', 'practice_late');

CREATE TABLE IF NOT EXISTS mary_daily_status (
    campaign_id BIGINT NOT NULL REFERENCES mary_campaigns(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    day_date DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'none',
    practice_points INT DEFAULT 0,
    contribution_points INT DEFAULT 0,
    evidence TEXT,
    plan_mode TEXT,
    closed BOOLEAN DEFAULT FALSE,
    closed_at TIMESTAMPTZ,
    PRIMARY KEY (campaign_id, user_id, day_date)
);

CREATE TABLE IF NOT EXISTS mary_daily_snapshots (
    campaign_id BIGINT NOT NULL REFERENCES mary_campaigns(id) ON DELETE CASCADE,
    day_date DATE NOT NULL,
    user_id BIGINT NOT NULL,
    rank INT NOT NULL,
    total INT NOT NULL,
    practice INT DEFAULT 0,
    contribution INT DEFAULT 0,
    streak INT DEFAULT 0,
    PRIMARY KEY (campaign_id, day_date, user_id)
);

CREATE TABLE IF NOT EXISTS mary_badges (
    id BIGSERIAL PRIMARY KEY,
    campaign_id BIGINT NOT NULL REFERENCES mary_campaigns(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    badge_key TEXT NOT NULL,
    day_date DATE NOT NULL,
    reason TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (campaign_id, user_id, badge_key)
);

CREATE TABLE IF NOT EXISTS mary_closed_days (
    campaign_id BIGINT NOT NULL REFERENCES mary_campaigns(id) ON DELETE CASCADE,
    day_date DATE NOT NULL,
    closed_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (campaign_id, day_date)
);

CREATE TABLE IF NOT EXISTS mary_reports (
    campaign_id BIGINT NOT NULL REFERENCES mary_campaigns(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    day_date DATE NOT NULL,
    kind TEXT NOT NULL DEFAULT 'student',
    sent_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (campaign_id, user_id, day_date, kind)
);

CREATE TABLE IF NOT EXISTS mary_admin_drafts (
    campaign_id BIGINT NOT NULL REFERENCES mary_campaigns(id) ON DELETE CASCADE,
    day_date DATE NOT NULL,
    kind TEXT NOT NULL,
    text TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (campaign_id, day_date, kind)
);

CREATE TABLE IF NOT EXISTS mary_appeals (
    id BIGSERIAL PRIMARY KEY,
    campaign_id BIGINT NOT NULL REFERENCES mary_campaigns(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    text TEXT,
    status TEXT DEFAULT 'pending',
    resolved_by BIGINT,
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS mary_flows (
    user_id BIGINT PRIMARY KEY,
    flow TEXT NOT NULL,
    payload JSONB DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS mary_updates (
    update_id BIGINT PRIMARY KEY,
    received_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS mary_locks (
    lock_key TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS mary_job_runs (
    job_key TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS mary_bot_state (
    key TEXT PRIMARY KEY,
    value JSONB DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS mary_messages_campaign_day ON mary_messages(campaign_id, day_date);
CREATE INDEX IF NOT EXISTS mary_messages_campaign_user ON mary_messages(campaign_id, user_id, id DESC);
CREATE INDEX IF NOT EXISTS mary_messages_unprocessed ON mary_messages(campaign_id, processed);
CREATE INDEX IF NOT EXISTS mary_points_campaign_user ON mary_points(campaign_id, user_id);
CREATE INDEX IF NOT EXISTS mary_points_campaign_day ON mary_points(campaign_id, day_date);
CREATE INDEX IF NOT EXISTS mary_badges_campaign_day ON mary_badges(campaign_id, day_date);
CREATE INDEX IF NOT EXISTS mary_members_user ON mary_members(user_id);
CREATE INDEX IF NOT EXISTS mary_appeals_campaign ON mary_appeals(campaign_id, status);

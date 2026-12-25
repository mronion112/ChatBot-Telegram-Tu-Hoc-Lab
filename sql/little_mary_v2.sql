-- Little Mary v2 (rule-based, DM) — schema moi, idempotent, khong dung bang cu.
-- Chay sau sql/little_mary.sql (legacy van giu nguyen).

CREATE TABLE IF NOT EXISTS lm2_students (
    user_id BIGINT PRIMARY KEY,
    username TEXT,
    display_name TEXT NOT NULL,
    lang TEXT NOT NULL DEFAULT 'vi',
    cefr_level TEXT CHECK (cefr_level IN ('A1', 'A2', 'B1', 'B2', 'C1')),
    knot TEXT CHECK (knot IN ('SPEAKING_CONFIDENCE', 'USING_EXPRESSIONS', 'NO_USAGE_CONTEXT', 'INCONSISTENT_RHYTHM', 'NO_ADJUSTMENT_METHOD')),
    reminder_time TEXT NOT NULL DEFAULT '10:00' CHECK (reminder_time ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'),
    next_knot TEXT CHECK (next_knot IN ('SPEAKING_CONFIDENCE', 'USING_EXPRESSIONS', 'NO_USAGE_CONTEXT', 'INCONSISTENT_RHYTHM', 'NO_ADJUSTMENT_METHOD')),
    onboarding_done BOOLEAN NOT NULL DEFAULT FALSE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    is_mock BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lm2_teachers (
    user_id BIGINT PRIMARY KEY,
    display_name TEXT,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    is_mock BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lm2_classes (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE,
    sheet_name TEXT NOT NULL UNIQUE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    sheet_sync_status TEXT NOT NULL DEFAULT 'pending' CHECK (sheet_sync_status IN ('pending', 'ready', 'error')),
    sheet_design_applied BOOLEAN NOT NULL DEFAULT FALSE,
    created_by BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lm2_teacher_classes (
    teacher_id BIGINT NOT NULL,
    class_id BIGINT NOT NULL REFERENCES lm2_classes(id) ON DELETE CASCADE,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (teacher_id, class_id)
);

CREATE TABLE IF NOT EXISTS lm2_class_memberships (
    id BIGSERIAL PRIMARY KEY,
    class_id BIGINT NOT NULL REFERENCES lm2_classes(id),
    user_id BIGINT NOT NULL REFERENCES lm2_students(user_id),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    left_at TIMESTAMPTZ
);

CREATE UNIQUE INDEX IF NOT EXISTS lm2_one_active_membership
    ON lm2_class_memberships(user_id) WHERE active;

ALTER TABLE lm2_class_memberships
    ADD COLUMN IF NOT EXISTS approved BOOLEAN NOT NULL DEFAULT TRUE;

CREATE INDEX IF NOT EXISTS lm2_memberships_pending
    ON lm2_class_memberships(approved, active);

CREATE TABLE IF NOT EXISTS lm2_cycles (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES lm2_students(user_id),
    knot TEXT NOT NULL CHECK (knot IN ('SPEAKING_CONFIDENCE', 'USING_EXPRESSIONS', 'NO_USAGE_CONTEXT', 'INCONSISTENT_RHYTHM', 'NO_ADJUSTMENT_METHOD')),
    start_date DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'completed', 'awaiting_next')),
    summary_sent_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS lm2_one_open_cycle
    ON lm2_cycles(user_id) WHERE status IN ('active', 'awaiting_next');

CREATE TABLE IF NOT EXISTS lm2_daily_assignments (
    id BIGSERIAL PRIMARY KEY,
    cycle_id BIGINT NOT NULL REFERENCES lm2_cycles(id),
    user_id BIGINT NOT NULL REFERENCES lm2_students(user_id),
    class_id BIGINT NOT NULL REFERENCES lm2_classes(id),
    local_date DATE NOT NULL,
    day_no INT NOT NULL CHECK (day_no BETWEEN 1 AND 7),
    knot TEXT NOT NULL,
    tasks_snapshot JSONB NOT NULL,
    content_version INT NOT NULL DEFAULT 1,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, local_date)
);

CREATE TABLE IF NOT EXISTS lm2_daily_ticks (
    id BIGSERIAL PRIMARY KEY,
    assignment_id BIGINT NOT NULL REFERENCES lm2_daily_assignments(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    task_id TEXT NOT NULL,
    toggled_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (assignment_id, task_id)
);

CREATE TABLE IF NOT EXISTS lm2_daily_status (
    user_id BIGINT NOT NULL REFERENCES lm2_students(user_id),
    local_date DATE NOT NULL,
    assignment_id BIGINT REFERENCES lm2_daily_assignments(id),
    class_id BIGINT REFERENCES lm2_classes(id),
    cycle_id BIGINT REFERENCES lm2_cycles(id),
    day_no INT,
    status TEXT NOT NULL CHECK (status IN ('COMPLETED', 'REST_DAY', 'UNCONFIRMED')),
    completed_count INT NOT NULL DEFAULT 0,
    confirmed_at TIMESTAMPTZ,
    points_awarded INT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, local_date)
);

CREATE TABLE IF NOT EXISTS lm2_task_completions (
    id BIGSERIAL PRIMARY KEY,
    assignment_id BIGINT NOT NULL REFERENCES lm2_daily_assignments(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    local_date DATE NOT NULL,
    task_id TEXT NOT NULL,
    title_snapshot TEXT,
    completed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (assignment_id, task_id)
);

CREATE TABLE IF NOT EXISTS lm2_notes (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES lm2_students(user_id),
    local_date DATE NOT NULL,
    cycle_id BIGINT,
    day_no INT,
    class_id BIGINT,
    text TEXT NOT NULL,
    is_late BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lm2_points_ledger (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES lm2_students(user_id),
    local_date DATE NOT NULL,
    points INT NOT NULL,
    reason TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS lm2_points_one_daily
    ON lm2_points_ledger(user_id, local_date) WHERE reason = 'DAILY_TASK';

CREATE TABLE IF NOT EXISTS lm2_streak_state (
    user_id BIGINT PRIMARY KEY REFERENCES lm2_students(user_id),
    current_streak INT NOT NULL DEFAULT 0,
    longest_streak INT NOT NULL DEFAULT 0,
    last_active_date DATE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lm2_badges (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES lm2_students(user_id),
    milestone_days INT NOT NULL,
    badge_name TEXT NOT NULL,
    awarded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, milestone_days)
);

CREATE TABLE IF NOT EXISTS lm2_vocab_words (
    id BIGSERIAL PRIMARY KEY,
    word TEXT NOT NULL,
    cefr TEXT NOT NULL CHECK (cefr IN ('A1', 'A2', 'B1', 'B2', 'C1')),
    pos TEXT,
    meaning_vi TEXT NOT NULL,
    ipa TEXT,
    example_en TEXT,
    example_vi TEXT,
    topic TEXT DEFAULT 'general',
    source TEXT DEFAULT 'vocabulary_seed_v1',
    UNIQUE (word, cefr)
);

CREATE TABLE IF NOT EXISTS lm2_student_vocab (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES lm2_students(user_id),
    word_id BIGINT REFERENCES lm2_vocab_words(id),
    word_text TEXT NOT NULL,
    meaning_vi TEXT,
    ipa TEXT,
    cefr TEXT,
    pos TEXT,
    example_en TEXT,
    topic TEXT,
    added_by TEXT DEFAULT 'student',
    local_date DATE NOT NULL,
    added_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_reviewed_at TIMESTAMPTZ,
    review_count INT NOT NULL DEFAULT 0
);

ALTER TABLE lm2_student_vocab ADD COLUMN IF NOT EXISTS pos TEXT;
ALTER TABLE lm2_student_vocab ADD COLUMN IF NOT EXISTS example_en TEXT;
ALTER TABLE lm2_student_vocab ADD COLUMN IF NOT EXISTS topic TEXT;
ALTER TABLE lm2_student_vocab ADD COLUMN IF NOT EXISTS added_by TEXT DEFAULT 'student';

CREATE UNIQUE INDEX IF NOT EXISTS lm2_student_vocab_uniq
    ON lm2_student_vocab(user_id, word_text);

CREATE TABLE IF NOT EXISTS lm2_class_transfers (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES lm2_students(user_id),
    from_class_id BIGINT REFERENCES lm2_classes(id),
    to_class_id BIGINT NOT NULL REFERENCES lm2_classes(id),
    performed_by BIGINT NOT NULL,
    reason TEXT,
    transferred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lm2_transfer_requests (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES lm2_students(user_id),
    from_class_id BIGINT REFERENCES lm2_classes(id),
    to_class_id BIGINT NOT NULL REFERENCES lm2_classes(id),
    reason TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    requested_by_email TEXT,
    decided_by_email TEXT,
    decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS lm2_transfer_requests_status
    ON lm2_transfer_requests(status, created_at DESC);

CREATE TABLE IF NOT EXISTS lm2_events (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT,
    event TEXT NOT NULL,
    class_id BIGINT,
    old_class_id BIGINT,
    cefr_level TEXT,
    knot TEXT,
    reminder_time TEXT,
    actor_id BIGINT,
    meta JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE lm2_events DROP CONSTRAINT IF EXISTS lm2_events_event_check;
ALTER TABLE lm2_events ADD CONSTRAINT lm2_events_event_check CHECK (
    event IN ('REGISTERED', 'CLASS_TRANSFERRED', 'PROFILE_UPDATED', 'DEACTIVATED', 'CLASS_CREATED')
);

CREATE TABLE IF NOT EXISTS lm2_teacher_report_log (
    class_id BIGINT NOT NULL REFERENCES lm2_classes(id),
    local_date DATE NOT NULL,
    teacher_id BIGINT NOT NULL,
    sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (class_id, local_date, teacher_id)
);

CREATE TABLE IF NOT EXISTS lm2_sheet_outbox (
    id BIGSERIAL PRIMARY KEY,
    record_key TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done', 'failed')),
    attempts INT NOT NULL DEFAULT 0,
    last_error TEXT,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS lm2_sheet_outbox_pending
    ON lm2_sheet_outbox(status, next_attempt_at);

CREATE TABLE IF NOT EXISTS lm2_sessions (
    user_id BIGINT PRIMARY KEY,
    state TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lm2_admins (
    id BIGSERIAL PRIMARY KEY,
    auth_user_id UUID,
    email TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL DEFAULT 'super_admin' CHECK (role IN ('super_admin')),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lm2_admin_audit (
    id BIGSERIAL PRIMARY KEY,
    admin_email TEXT,
    admin_user_id UUID,
    action TEXT NOT NULL,
    target TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lm2_updates (
    update_id BIGINT PRIMARY KEY,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lm2_locks (
    lock_key TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lm2_job_runs (
    job_key TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lm2_bot_state (
    key TEXT PRIMARY KEY,
    value JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS lm2_notes_user_date ON lm2_notes(user_id, local_date);
CREATE INDEX IF NOT EXISTS lm2_status_class_date ON lm2_daily_status(class_id, local_date);
CREATE INDEX IF NOT EXISTS lm2_assignments_date ON lm2_daily_assignments(local_date);
CREATE INDEX IF NOT EXISTS lm2_completions_user_date ON lm2_task_completions(user_id, local_date);
CREATE INDEX IF NOT EXISTS lm2_transfers_user ON lm2_class_transfers(user_id, transferred_at DESC);
CREATE INDEX IF NOT EXISTS lm2_events_created ON lm2_events(created_at DESC);

-- ============================================================
-- RPCs (transaction atomic cho cac thao tac nhieu bang)
-- ============================================================

CREATE OR REPLACE FUNCTION lm2_rpc_confirm_day(
    p_user_id BIGINT,
    p_local_date DATE,
    p_task_ids TEXT[]
) RETURNS JSONB
LANGUAGE plpgsql
AS $$
DECLARE
    v_now TIMESTAMPTZ := NOW();
    v_today DATE;
    v_offset INT := 0;
    v_a lm2_daily_assignments%ROWTYPE;
    v_s lm2_daily_status%ROWTYPE;
    v_streak lm2_streak_state%ROWTYPE;
    v_was_completed BOOLEAN := FALSE;
    v_points INT := 0;
    v_count INT := 0;
    v_distinct INT := 0;
    v_matched INT := 0;
    v_tid TEXT;
    v_title TEXT;
    v_cur INT := 0;
    v_long INT := 0;
BEGIN
    SELECT COALESCE((SELECT (value #>> '{}')::int FROM lm2_bot_state WHERE key = 'demo:offset:' || p_user_id), 0) INTO v_offset;
    v_today := (NOW() AT TIME ZONE 'Asia/Ho_Chi_Minh')::DATE + v_offset;
    IF p_local_date IS NULL OR p_local_date <> v_today THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'date_closed');
    END IF;
    v_count := COALESCE(array_length(p_task_ids, 1), 0);
    IF v_count = 0 THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'no_tasks');
    END IF;

    SELECT * INTO v_a
      FROM lm2_daily_assignments
     WHERE user_id = p_user_id AND local_date = p_local_date
     FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'no_assignment');
    END IF;

    SELECT COUNT(*) INTO v_distinct
      FROM (SELECT DISTINCT unnest(p_task_ids) AS tid) s;
    IF v_distinct <> v_count THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'duplicate_tasks');
    END IF;

    SELECT COUNT(*) INTO v_matched
      FROM (SELECT DISTINCT unnest(p_task_ids) AS tid) s
     WHERE s.tid IN (SELECT jsonb_array_elements_text(v_a.tasks_snapshot -> 'task_ids'));
    IF v_matched <> v_count THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'invalid_tasks');
    END IF;

    SELECT * INTO v_s
      FROM lm2_daily_status
     WHERE user_id = p_user_id AND local_date = p_local_date
     FOR UPDATE;
    v_was_completed := FOUND AND v_s.status = 'COMPLETED';

    DELETE FROM lm2_task_completions WHERE assignment_id = v_a.id;
    FOR v_tid IN SELECT DISTINCT unnest(p_task_ids) LOOP
        SELECT COALESCE(t ->> 'title', '') INTO v_title
          FROM jsonb_array_elements(v_a.tasks_snapshot -> 'tasks') AS t
         WHERE t ->> 'id' = v_tid;
        INSERT INTO lm2_task_completions (assignment_id, user_id, local_date, task_id, title_snapshot, completed_at)
        VALUES (v_a.id, p_user_id, p_local_date, v_tid, v_title, v_now);
    END LOOP;

    IF v_was_completed THEN
        v_points := COALESCE(v_s.points_awarded, 5);
    ELSE
        v_points := 5;
        INSERT INTO lm2_points_ledger (user_id, local_date, points, reason, idempotency_key)
        VALUES (p_user_id, p_local_date, 5, 'DAILY_TASK',
                'DAILY_TASK:' || p_user_id || ':' || to_char(p_local_date, 'YYYY-MM-DD'))
        ON CONFLICT (idempotency_key) DO NOTHING;

        SELECT * INTO v_streak FROM lm2_streak_state WHERE user_id = p_user_id FOR UPDATE;
        IF v_streak.last_active_date = p_local_date THEN
            v_cur := v_streak.current_streak;
            v_long := v_streak.longest_streak;
        ELSE
            IF v_streak.last_active_date = p_local_date - 1 THEN
                v_cur := COALESCE(v_streak.current_streak, 0) + 1;
            ELSE
                v_cur := 1;
            END IF;
            v_long := GREATEST(COALESCE(v_streak.longest_streak, 0), v_cur);
            INSERT INTO lm2_streak_state (user_id, current_streak, longest_streak, last_active_date, updated_at)
            VALUES (p_user_id, v_cur, v_long, p_local_date, v_now)
            ON CONFLICT (user_id) DO UPDATE
               SET current_streak = EXCLUDED.current_streak,
                   longest_streak = EXCLUDED.longest_streak,
                   last_active_date = EXCLUDED.last_active_date,
                   updated_at = EXCLUDED.updated_at;
        END IF;
    END IF;

    INSERT INTO lm2_daily_status (
        user_id, local_date, assignment_id, class_id, cycle_id, day_no,
        status, completed_count, confirmed_at, points_awarded, updated_at
    )
    VALUES (
        p_user_id, p_local_date, v_a.id, v_a.class_id, v_a.cycle_id, v_a.day_no,
        'COMPLETED', v_count, COALESCE(v_s.confirmed_at, v_now), v_points, v_now
    )
    ON CONFLICT (user_id, local_date) DO UPDATE
       SET status = 'COMPLETED',
           completed_count = EXCLUDED.completed_count,
           confirmed_at = EXCLUDED.confirmed_at,
           points_awarded = EXCLUDED.points_awarded,
           updated_at = EXCLUDED.updated_at;

    SELECT current_streak, longest_streak INTO v_cur, v_long
      FROM lm2_streak_state WHERE user_id = p_user_id;

    RETURN jsonb_build_object(
        'ok', TRUE,
        'status', 'COMPLETED',
        'completed_count', v_count,
        'points_awarded', v_points,
        'already_completed', v_was_completed,
        'current_streak', COALESCE(v_cur, 0),
        'longest_streak', COALESCE(v_long, 0),
        'class_id', v_a.class_id,
        'cycle_id', v_a.cycle_id,
        'day_no', v_a.day_no
    );
END;
$$;

CREATE OR REPLACE FUNCTION lm2_rpc_mark_rest(
    p_user_id BIGINT,
    p_local_date DATE
) RETURNS JSONB
LANGUAGE plpgsql
AS $$
DECLARE
    v_now TIMESTAMPTZ := NOW();
    v_today DATE;
    v_offset INT := 0;
    v_a lm2_daily_assignments%ROWTYPE;
    v_s lm2_daily_status%ROWTYPE;
BEGIN
    SELECT COALESCE((SELECT (value #>> '{}')::int FROM lm2_bot_state WHERE key = 'demo:offset:' || p_user_id), 0) INTO v_offset;
    v_today := (NOW() AT TIME ZONE 'Asia/Ho_Chi_Minh')::DATE + v_offset;
    IF p_local_date IS NULL OR p_local_date <> v_today THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'date_closed');
    END IF;
    SELECT * INTO v_a
      FROM lm2_daily_assignments
     WHERE user_id = p_user_id AND local_date = p_local_date
     FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'no_assignment');
    END IF;
    SELECT * INTO v_s
      FROM lm2_daily_status
     WHERE user_id = p_user_id AND local_date = p_local_date
     FOR UPDATE;
    IF FOUND AND v_s.status = 'COMPLETED' THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'already_completed');
    END IF;
    INSERT INTO lm2_daily_status (
        user_id, local_date, assignment_id, class_id, cycle_id, day_no,
        status, completed_count, confirmed_at, points_awarded, updated_at
    )
    VALUES (
        p_user_id, p_local_date, v_a.id, v_a.class_id, v_a.cycle_id, v_a.day_no,
        'REST_DAY', 0, NULL, 0, v_now
    )
    ON CONFLICT (user_id, local_date) DO UPDATE
       SET status = 'REST_DAY', completed_count = 0, updated_at = EXCLUDED.updated_at;
    RETURN jsonb_build_object('ok', TRUE, 'status', 'REST_DAY');
END;
$$;

CREATE OR REPLACE FUNCTION lm2_rpc_transfer_student(
    p_actor BIGINT,
    p_user_id BIGINT,
    p_to_class BIGINT,
    p_reason TEXT
) RETURNS JSONB
LANGUAGE plpgsql
AS $$
DECLARE
    v_from_id BIGINT;
    v_from_name TEXT;
    v_to_name TEXT;
    v_event_id BIGINT;
    v_now TIMESTAMPTZ := NOW();
BEGIN
    SELECT m.class_id, c.name INTO v_from_id, v_from_name
      FROM lm2_class_memberships m
      JOIN lm2_classes c ON c.id = m.class_id
     WHERE m.user_id = p_user_id AND m.active
     FOR UPDATE OF m;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'no_active_class');
    END IF;
    SELECT name INTO v_to_name FROM lm2_classes WHERE id = p_to_class;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'class_not_found');
    END IF;
    IF v_from_id = p_to_class THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'same_class');
    END IF;
    BEGIN
        UPDATE lm2_class_memberships
           SET active = FALSE, left_at = v_now
         WHERE user_id = p_user_id AND active;
        INSERT INTO lm2_class_memberships (class_id, user_id, active, joined_at)
        VALUES (p_to_class, p_user_id, TRUE, v_now);
    EXCEPTION WHEN unique_violation THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'concurrent_transfer');
    END;
    INSERT INTO lm2_class_transfers (user_id, from_class_id, to_class_id, performed_by, reason, transferred_at)
    VALUES (p_user_id, v_from_id, p_to_class, p_actor, p_reason, v_now);
    INSERT INTO lm2_events (user_id, event, class_id, old_class_id, actor_id, meta, created_at)
    VALUES (p_user_id, 'CLASS_TRANSFERRED', p_to_class, v_from_id, p_actor,
            jsonb_build_object('reason', COALESCE(p_reason, '')), v_now)
    RETURNING id INTO v_event_id;
    RETURN jsonb_build_object(
        'ok', TRUE,
        'event_id', v_event_id,
        'from_class_id', v_from_id,
        'to_class_id', p_to_class,
        'from_name', v_from_name,
        'to_name', v_to_name
    );
END;
$$;

CREATE OR REPLACE FUNCTION lm2_rpc_create_class(
    p_teacher_id BIGINT,
    p_name TEXT,
    p_name_key TEXT,
    p_sheet_name TEXT
) RETURNS JSONB
LANGUAGE plpgsql
AS $$
DECLARE
    v_id BIGINT;
BEGIN
    BEGIN
        INSERT INTO lm2_classes (name, name_key, sheet_name, created_by)
        VALUES (p_name, p_name_key, p_sheet_name, p_teacher_id)
        RETURNING id INTO v_id;
    EXCEPTION WHEN unique_violation THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'duplicate_name');
    END;
    IF p_teacher_id IS NOT NULL THEN
        INSERT INTO lm2_teacher_classes (teacher_id, class_id)
        VALUES (p_teacher_id, v_id)
        ON CONFLICT (teacher_id, class_id) DO NOTHING;
        INSERT INTO lm2_teachers (user_id)
        VALUES (p_teacher_id)
        ON CONFLICT (user_id) DO NOTHING;
    END IF;
    RETURN jsonb_build_object('ok', TRUE, 'class_id', v_id);
END;
$$;

CREATE OR REPLACE FUNCTION lm2_rpc_start_cycle(
    p_user_id BIGINT,
    p_knot TEXT,
    p_start_date DATE
) RETURNS JSONB
LANGUAGE plpgsql
AS $$
DECLARE
    v_id BIGINT;
BEGIN
    IF EXISTS (SELECT 1 FROM lm2_cycles WHERE user_id = p_user_id AND status = 'active') THEN
        RETURN jsonb_build_object('ok', FALSE, 'error', 'active_cycle_exists');
    END IF;
    UPDATE lm2_cycles
       SET status = 'completed', completed_at = COALESCE(completed_at, NOW())
     WHERE user_id = p_user_id AND status = 'awaiting_next';
    INSERT INTO lm2_cycles (user_id, knot, start_date, status)
    VALUES (p_user_id, p_knot, p_start_date, 'active')
    RETURNING id INTO v_id;
    RETURN jsonb_build_object('ok', TRUE, 'cycle_id', v_id, 'start_date', p_start_date);
END;
$$;

-- ============================================================
-- RLS lockdown (idempotent): chan anon/authenticated doc/ghi truc tiep
-- qua publishable key; service_role (server) bypass RLS.
-- Chi ap dung cho bang/ham lm2_*, khong dung legacy.
-- ============================================================
DO $$
DECLARE
    t RECORD;
    f RECORD;
    has_roles BOOLEAN;
BEGIN
    SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') INTO has_roles;
    IF has_roles THEN
        FOR t IN
            SELECT tablename FROM pg_tables
             WHERE schemaname = 'public' AND tablename LIKE 'lm2\_%' ESCAPE '\'
        LOOP
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
            EXECUTE format('REVOKE ALL ON TABLE public.%I FROM anon, authenticated', t.tablename);
        END LOOP;
        FOR f IN
            SELECT p.oid::regprocedure AS sig
              FROM pg_proc p
              JOIN pg_namespace n ON n.oid = p.pronamespace
             WHERE n.nspname = 'public' AND p.proname LIKE 'lm2\_rpc\_%' ESCAPE '\'
        LOOP
            EXECUTE format('REVOKE ALL ON FUNCTION public.%s FROM PUBLIC', f.sig);
            EXECUTE format('REVOKE ALL ON FUNCTION public.%s FROM anon, authenticated', f.sig);
            EXECUTE format('GRANT EXECUTE ON FUNCTION public.%s TO postgres', f.sig);
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                EXECUTE format('GRANT EXECUTE ON FUNCTION public.%s TO service_role', f.sig);
            END IF;
        END LOOP;
    END IF;
END $$;

-- ============================================================
-- Rollback (khong xoa du lieu legacy):
--   DROP FUNCTION IF EXISTS lm2_rpc_confirm_day(BIGINT, DATE, TEXT[]);
--   DROP FUNCTION IF EXISTS lm2_rpc_mark_rest(BIGINT, DATE);
--   DROP FUNCTION IF EXISTS lm2_rpc_transfer_student(BIGINT, BIGINT, BIGINT, TEXT);
--   DROP FUNCTION IF EXISTS lm2_rpc_create_class(BIGINT, TEXT, TEXT, TEXT);
--   DROP FUNCTION IF EXISTS lm2_rpc_start_cycle(BIGINT, TEXT, DATE);
--   (chi DROP TABLE lm2_* khi da backup day du va chu dong xac nhan)
-- ============================================================

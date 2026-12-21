CREATE TABLE IF NOT EXISTS students (
    user_id BIGINT PRIMARY KEY,
    username TEXT,
    full_name TEXT,
    student_code TEXT,
    note TEXT
);

CREATE TABLE IF NOT EXISTS groups (
    chat_id BIGINT PRIMARY KEY,
    title TEXT
);

CREATE TABLE IF NOT EXISTS enrollments (
    chat_id BIGINT REFERENCES groups(chat_id),
    user_id BIGINT REFERENCES students(user_id),
    PRIMARY KEY (chat_id, user_id)
);

CREATE TABLE IF NOT EXISTS messages (
    id SERIAL PRIMARY KEY,
    chat_id BIGINT,
    user_id BIGINT REFERENCES students(user_id),
    text TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS teacher_sessions (
    teacher_id BIGINT PRIMARY KEY,
    current_chat_id BIGINT REFERENCES groups(chat_id),
    last_viewed_at TIMESTAMP,
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS view_history (
    id SERIAL PRIMARY KEY,
    teacher_id BIGINT,
    chat_id BIGINT REFERENCES groups(chat_id),
    from_time TIMESTAMP,
    to_time TIMESTAMP,
    summary_text TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

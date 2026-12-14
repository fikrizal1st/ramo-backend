-- SQL untuk membuat tabel users_bot
CREATE TABLE IF NOT EXISTS users_bot (
    id SERIAL PRIMARY KEY,
    username VARCHAR(100) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    status VARCHAR(50),
    connection_status VARCHAR(50),
    captcha_status VARCHAR(50),
    cookies JSONB,
    description TEXT,
    default_prompt_ai TEXT,
    default_answer TEXT,
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
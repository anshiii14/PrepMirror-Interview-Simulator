CREATE DATABASE IF NOT EXISTS readme_simulator;
USE readme_simulator;

CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sessions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    project_name VARCHAR(255),
    readme_text TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS questions_answers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    session_id INT,
    question TEXT,
    answer TEXT,
    topic VARCHAR(100),
    is_followup BOOLEAN DEFAULT FALSE,
    skipped BOOLEAN DEFAULT FALSE,
    skip_reason VARCHAR(50),                -- 'dont_know', 'cant_articulate', 'not_relevant'
    gap_analysis TEXT,                      -- what was missing in the answer
    keywords_expected TEXT,                 -- JSON array
    keywords_hit TEXT,                      -- JSON array
    keywords_missed TEXT,                   -- JSON array
    interviewer_impression TEXT,            -- one line reaction
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

CREATE TABLE IF NOT EXISTS results (
    id INT AUTO_INCREMENT PRIMARY KEY,
    session_id INT UNIQUE,
    strong_topics TEXT,                     -- JSON array
    weak_topics TEXT,                       -- JSON array
    most_missed_keywords TEXT,              -- JSON array
    overall_impression TEXT,                -- 2-3 sentence summary
    top_tip TEXT,
    total_questions INT DEFAULT 0,
    followup_count INT DEFAULT 0,
    skipped_count INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

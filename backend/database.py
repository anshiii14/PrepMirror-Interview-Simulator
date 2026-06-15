import os
import mysql.connector
import json
import hashlib

def get_connection():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", 3306)),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "readme_simulator")
    )

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

# =====================
# AUTH
# =====================

def create_user(name, email, password):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (%s, %s, %s)",
            (name, email, hash_password(password))
        )
        conn.commit()
        return cursor.lastrowid
    except mysql.connector.IntegrityError:
        return None
    finally:
        cursor.close()
        conn.close()

def verify_user(email, password):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
    user = cursor.fetchone()
    cursor.close()
    conn.close()
    if user and user['password_hash'] == hash_password(password):
        return user
    return None

# =====================
# SESSIONS
# =====================

def create_session(project_name, readme_text, user_id=None):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO sessions (project_name, readme_text, user_id) VALUES (%s, %s, %s)",
        (project_name, readme_text, user_id)
    )
    conn.commit()
    session_id = cursor.lastrowid
    cursor.close()
    conn.close()
    return session_id

def get_session(session_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM sessions WHERE id = %s", (session_id,))
    row = cursor.fetchone()
    cursor.close()
    conn.close()
    if row and row.get('created_at'):
        row['created_at'] = str(row['created_at'])
    return row

def get_user_sessions(user_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT s.id, s.project_name, s.created_at,
               r.strong_topics, r.weak_topics, r.overall_impression,
               r.total_questions, r.skipped_count, r.top_tip
        FROM sessions s
        LEFT JOIN results r ON s.id = r.session_id
        WHERE s.user_id = %s
        ORDER BY s.created_at DESC
    """, (user_id,))
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    for row in rows:
        row['created_at'] = str(row['created_at'])
        if row['strong_topics']:
            row['strong_topics'] = json.loads(row['strong_topics'])
        if row['weak_topics']:
            row['weak_topics'] = json.loads(row['weak_topics'])
    return rows

# =====================
# QUESTIONS & ANSWERS
# =====================

def save_qa(session_id, question, answer, topic,
            is_followup=False, skipped=False, skip_reason=None,
            gap_analysis=None, keywords_expected=None,
            keywords_hit=None, keywords_missed=None,
            interviewer_impression=None):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO questions_answers
        (session_id, question, answer, topic, is_followup, skipped, skip_reason,
         gap_analysis, keywords_expected, keywords_hit, keywords_missed, interviewer_impression)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """, (
        session_id, question, answer, topic,
        is_followup, skipped, skip_reason,
        gap_analysis,
        json.dumps(keywords_expected or []),
        json.dumps(keywords_hit or []),
        json.dumps(keywords_missed or []),
        interviewer_impression
    ))
    conn.commit()
    cursor.close()
    conn.close()

def get_all_qa(session_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        "SELECT * FROM questions_answers WHERE session_id = %s ORDER BY created_at",
        (session_id,)
    )
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    for row in rows:
        row['created_at'] = str(row['created_at'])
        for field in ['keywords_expected', 'keywords_hit', 'keywords_missed']:
            if row.get(field):
                row[field] = json.loads(row[field])
            else:
                row[field] = []
    return rows

# =====================
# RESULTS
# =====================

def save_result(session_id, strong_topics, weak_topics, most_missed_keywords,
                overall_impression, top_tip, total_questions, followup_count, skipped_count):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO results
        (session_id, strong_topics, weak_topics, most_missed_keywords,
         overall_impression, top_tip, total_questions, followup_count, skipped_count)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
        strong_topics=%s, weak_topics=%s, most_missed_keywords=%s,
        overall_impression=%s, top_tip=%s, total_questions=%s,
        followup_count=%s, skipped_count=%s
    """, (
        session_id,
        json.dumps(strong_topics), json.dumps(weak_topics), json.dumps(most_missed_keywords),
        overall_impression, top_tip, total_questions, followup_count, skipped_count,
        json.dumps(strong_topics), json.dumps(weak_topics), json.dumps(most_missed_keywords),
        overall_impression, top_tip, total_questions, followup_count, skipped_count
    ))
    conn.commit()
    cursor.close()
    conn.close()

def get_result(session_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM results WHERE session_id = %s", (session_id,))
    result = cursor.fetchone()
    cursor.close()
    conn.close()
    if result:
        for field in ['strong_topics', 'weak_topics', 'most_missed_keywords']:
            if result.get(field):
                result[field] = json.loads(result[field])
            else:
                result[field] = []
        if result.get('created_at'):
            result['created_at'] = str(result['created_at'])
    return result

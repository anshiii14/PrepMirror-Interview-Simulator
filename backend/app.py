from flask import Flask, request, jsonify, send_from_directory, session
from flask_cors import CORS
import os, sys

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

sys.path.append(os.path.dirname(__file__))
import database as db
import gemini as ai

app = Flask(__name__, static_folder="../frontend", static_url_path="")
secret_key = os.environ.get("FLASK_SECRET")
if not secret_key:
    secret_key = "pR3pM1rr0r-7H1s1s4Str0ngL0c4lD3vK3y-2026"
app.secret_key = secret_key
app.config["SECRET_KEY"] = secret_key
CORS(app, supports_credentials=True)


def get_json_payload():
    if not request.is_json:
        return None, (jsonify({"error": "Expected JSON payload"}), 400)
    data = request.get_json(silent=True)
    if data is None:
        return None, (jsonify({"error": "Invalid JSON payload"}), 400)
    return data, None


@app.errorhandler(Exception)
def handle_unhandled_exception(e):
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        if request.path.startswith("/api/"):
            return jsonify({"error": e.description}), e.code
        raise e

    app.logger.exception("Unhandled exception")
    error_message = str(e) if app.debug else "Internal server error"
    if request.path.startswith("/api/"):
        return jsonify({"error": error_message}), 500
    raise e


# =====================
# SERVE PAGES
# =====================

@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")

@app.route("/interview")
def interview():
    return send_from_directory(app.static_folder, "interview.html")

@app.route("/result")
def result():
    return send_from_directory(app.static_folder, "result.html")

@app.route("/login")
def login_page():
    return send_from_directory(app.static_folder, "login.html")

@app.route("/signup")
def signup_page():
    return send_from_directory(app.static_folder, "signup.html")

@app.route("/history")
def history_page():
    return send_from_directory(app.static_folder, "history.html")


# =====================
# AUTH
# =====================

@app.route("/api/signup", methods=["POST"])
def signup():
    data, error = get_json_payload()
    if error:
        return error

    name = data.get("name", "").strip()
    email = data.get("email", "").strip()
    password = data.get("password", "")

    if not name or not email or not password:
        return jsonify({"error": "All fields required"}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters"}), 400

    user_id = db.create_user(name, email, password)
    if not user_id:
        return jsonify({"error": "Email already registered"}), 409

    session['user_id'] = user_id
    session['user_name'] = name
    session['user_email'] = email
    return jsonify({"user_id": user_id, "name": name, "email": email})


@app.route("/api/login", methods=["POST"])
def login():
    data, error = get_json_payload()
    if error:
        return error

    email = data.get("email", "").strip()
    password = data.get("password", "")

    user = db.verify_user(email, password)
    if not user:
        return jsonify({"error": "Invalid email or password"}), 401

    session['user_id'] = user['id']
    session['user_name'] = user['name']
    session['user_email'] = user['email']
    return jsonify({"user_id": user['id'], "name": user['name'], "email": user['email']})


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"success": True})


@app.route("/api/me", methods=["GET"])
def me():
    if 'user_id' in session:
        return jsonify({
            "logged_in": True,
            "user_id": session['user_id'],
            "name": session['user_name'],
            "email": session['user_email']
        })
    return jsonify({"logged_in": False})


# =====================
# INTERVIEW
# =====================

@app.route("/api/start", methods=["POST"])
def start_interview():
    data, error = get_json_payload()
    if error:
        return error

    readme_text = data.get("readme_text", "")
    if not readme_text:
        return jsonify({"error": "No README provided"}), 400

    user_id = session.get('user_id')
    project_analysis = ai.analyze_readme(readme_text)
    session_id = db.create_session(project_analysis["project_name"], readme_text, user_id)
    first_q = ai.generate_first_question(project_analysis)

    return jsonify({
        "session_id": session_id,
        "project_name": project_analysis["project_name"],
        "project_analysis": project_analysis,
        "question": first_q["question"],
        "topic": first_q["topic"]
    })


@app.route("/api/answer", methods=["POST"])
def submit_answer():
    data, error = get_json_payload()
    if error:
        return error

    session_id = data.get("session_id")
    question = data.get("question")
    answer = data.get("answer", "").strip()
    topic = data.get("topic")
    project_analysis = data.get("project_analysis")
    conversation_history = data.get("conversation_history", [])
    topics_covered = data.get("topics_covered", [])

    if not answer:
        return jsonify({"error": "No answer provided"}), 400

    result = ai.evaluate_and_next(
        project_analysis, conversation_history,
        question, answer, topic, topics_covered
    )

    db.save_qa(
        session_id=session_id,
        question=question,
        answer=answer,
        topic=topic,
        is_followup=result.get("is_followup", False),
        skipped=False,
        gap_analysis=result.get("gap_analysis"),
        keywords_expected=result.get("keywords_expected", []),
        keywords_hit=result.get("keywords_hit", []),
        keywords_missed=result.get("keywords_missed", []),
        interviewer_impression=result.get("interviewer_impression")
    )

    return jsonify({
        "gap_analysis": result.get("gap_analysis"),
        "keywords_hit": result.get("keywords_hit", []),
        "keywords_missed": result.get("keywords_missed", []),
        "interviewer_impression": result.get("interviewer_impression"),
        "next_action": result.get("next_action"),
        "next_question": result.get("next_question"),
        "next_topic": result.get("next_topic"),
        "is_followup": result.get("is_followup", False)
    })


@app.route("/api/skip", methods=["POST"])
def skip_question():
    data, error = get_json_payload()
    if error:
        return error

    session_id = data.get("session_id")
    question = data.get("question")
    topic = data.get("topic")
    skip_reason = data.get("skip_reason", "dont_know")  # dont_know | cant_articulate | not_relevant
    project_analysis = data.get("project_analysis")
    topics_covered = data.get("topics_covered", [])

    db.save_qa(
        session_id=session_id,
        question=question,
        answer="[SKIPPED]",
        topic=topic,
        is_followup=False,
        skipped=True,
        skip_reason=skip_reason,
        gap_analysis="Question was skipped.",
        keywords_expected=[],
        keywords_hit=[],
        keywords_missed=[],
        interviewer_impression=f"Skipped — reason: {skip_reason.replace('_', ' ')}"
    )

    if topic not in topics_covered:
        topics_covered.append(topic)

    result = ai.generate_next_question(project_analysis, topics_covered)
    return jsonify(result)


@app.route("/api/report", methods=["POST"])
def get_report():
    data, error = get_json_payload()
    if error:
        return error

    session_id = data.get("session_id")
    project_analysis = data.get("project_analysis")

    all_qa = db.get_all_qa(session_id)
    report = ai.generate_report(project_analysis, all_qa)

    db.save_result(
        session_id=session_id,
        strong_topics=report.get("strong_topics", []),
        weak_topics=report.get("weak_topics", []),
        most_missed_keywords=report.get("most_missed_keywords", []),
        overall_impression=report.get("overall_impression", ""),
        top_tip=report.get("top_tip", ""),
        total_questions=len(all_qa),
        followup_count=sum(1 for qa in all_qa if qa.get("is_followup")),
        skipped_count=sum(1 for qa in all_qa if qa.get("skipped"))
    )

    return jsonify(report)


# =====================
# HISTORY
# =====================

@app.route("/api/history", methods=["GET"])
def get_history():
    if 'user_id' not in session:
        return jsonify({"error": "Not logged in"}), 401
    sessions = db.get_user_sessions(session['user_id'])
    return jsonify(sessions)


@app.route("/api/history/<int:session_id>", methods=["GET"])
def get_session_detail(session_id):
    if 'user_id' not in session:
        return jsonify({"error": "Not logged in"}), 401
    session_data = db.get_session(session_id)
    qa_list = db.get_all_qa(session_id)
    result = db.get_result(session_id)
    return jsonify({"session": session_data, "qa": qa_list, "result": result})


if __name__ == "__main__":
    app.run(debug=True, port=5000)

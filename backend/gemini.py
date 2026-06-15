from groq import Groq
import json
import os
import re

GROQ_API_KEY = os.environ.get("GROQ_API_KEY") or os.environ.get("SERVICE_API_KEY")
if not GROQ_API_KEY or GROQ_API_KEY.startswith("your_groq_api_key_here"):
    raise RuntimeError("Groq API key is missing. Set GROQ_API_KEY or SERVICE_API_KEY in your environment.")

client = Groq(api_key=GROQ_API_KEY)
MODEL = "llama-3.3-70b-versatile"


def _generate(prompt):
    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7
    )
    text = response.choices[0].message.content.strip()
    text = re.sub(r"```json|```", "", text).strip()
    return text


# =====================
# STEP 1: ANALYZE README
# =====================

def analyze_readme(readme_text):
    prompt = f"""
    You are analyzing a software project README for an interview preparation tool.
    Extract the following and return ONLY a JSON object, no extra text:
    {{
        "project_name": "name of the project",
        "problem_solved": "what problem does this project solve",
        "tech_stack": ["list", "of", "technologies"],
        "key_features": ["feature 1", "feature 2"],
        "topics": ["problem statement", "tech stack", "features", "system design", "challenges", "improvements"]
    }}
    README:
    {readme_text}
    """
    return json.loads(_generate(prompt))


# =====================
# STEP 2: FIRST QUESTION
# =====================

def generate_first_question(project_analysis):
    prompt = f"""
    You are a strict technical interviewer at a bank interviewing a student for an internship.
    Project: {project_analysis['project_name']}
    Problem: {project_analysis['problem_solved']}
    Tech stack: {', '.join(project_analysis['tech_stack'])}

    Ask ONE broad opening question asking them to explain the project.
    Return ONLY JSON:
    {{
        "question": "your question",
        "topic": "problem statement"
    }}
    """
    return json.loads(_generate(prompt))


# =====================
# STEP 3: EVALUATE ANSWER
# New system: Gap Analysis + Keywords + Interviewer Impression
# No score — richer qualitative feedback
# =====================

def evaluate_and_next(project_analysis, conversation_history, current_question, current_answer, current_topic, topics_covered):
    history_str = ""
    for i, qa in enumerate(conversation_history):
        history_str += f"Q{i+1}: {qa['question']}\nA{i+1}: {qa['answer']}\n\n"

    prompt = f"""
    You are a strict technical interviewer at a bank evaluating a student's answer.

    PROJECT:
    - Name: {project_analysis['project_name']}
    - Problem: {project_analysis['problem_solved']}
    - Tech stack: {', '.join(project_analysis['tech_stack'])}
    - Features: {', '.join(project_analysis['key_features'])}

    INTERVIEW HISTORY:
    {history_str}

    CURRENT:
    Question: {current_question}
    Topic: {current_topic}
    Student Answer: {current_answer}

    Topics covered so far: {topics_covered}
    All topics to cover: {project_analysis['topics']}

    EVALUATE using this system:

    1. GAP ANALYSIS: What key concepts/explanations were missing from their answer?
       Be specific — say exactly what they should have mentioned and why.
       If the answer was strong, say what made it good.

    2. KEYWORDS: 
       - keywords_expected: 4-6 technical terms a strong answer would include for this topic
       - keywords_hit: which of those the student actually mentioned (or synonyms)
       - keywords_missed: which they missed

    3. INTERVIEWER IMPRESSION: One honest sentence — how would a real interviewer react?
       Be direct. E.g. "Strong answer, shows real understanding." or "Too vague — just named tools without explaining why."

    4. FOLLOW-UP DECISION:
       - If answer was weak (missed >2 keywords, vague, no specifics): ask a follow-up on SAME topic
       - If answer was strong: move to next uncovered topic
       - If all topics covered OR max 2 follow-ups on this topic already: end
       - Max follow-ups per topic: 2

    Return ONLY a JSON object:
    {{
        "gap_analysis": "specific gap analysis text",
        "keywords_expected": ["kw1", "kw2", "kw3", "kw4"],
        "keywords_hit": ["kw1"],
        "keywords_missed": ["kw2", "kw3", "kw4"],
        "interviewer_impression": "one honest sentence",
        "next_action": "followup" or "next_topic" or "end",
        "next_question": "next question to ask (null if end)",
        "next_topic": "topic name (null if end)",
        "is_followup": true or false
    }}
    """
    return json.loads(_generate(prompt))


# =====================
# STEP 4: GENERATE NEXT QUESTION ON SKIP
# No evaluation — just move to next topic
# =====================

def generate_next_question(project_analysis, topics_covered):
    all_topics = project_analysis['topics']
    remaining = [t for t in all_topics if t not in topics_covered]

    if not remaining:
        return {"next_action": "end", "next_question": None, "next_topic": None}

    next_topic = remaining[0]
    prompt = f"""
    You are a technical interviewer. The candidate skipped the previous question.
    Ask ONE fresh interview question about: {next_topic}
    
    Project: {project_analysis['project_name']}
    Tech stack: {', '.join(project_analysis['tech_stack'])}

    Return ONLY JSON:
    {{"question": "your question", "topic": "{next_topic}"}}
    """
    result = json.loads(_generate(prompt))
    return {
        "next_action": "next_topic",
        "next_question": result["question"],
        "next_topic": result["topic"]
    }


# =====================
# STEP 5: FINAL REPORT
# =====================

def generate_report(project_analysis, all_qa):
    # Build summary for Groq
    qa_summary = ""
    all_missed = []

    for qa in all_qa:
        if qa.get('skipped'):
            qa_summary += f"\nTopic: {qa['topic']} — SKIPPED (reason: {qa.get('skip_reason', 'unknown')})\n---"
        else:
            missed = qa.get('keywords_missed') or []
            all_missed.extend(missed)
            qa_summary += f"""
Topic: {qa['topic']}
Q: {qa['question']}
A: {qa['answer']}
Gap: {qa.get('gap_analysis', '')}
Keywords missed: {', '.join(missed)}
Impression: {qa.get('interviewer_impression', '')}
Follow-up needed: {qa.get('is_followup', False)}
---"""

    # Count keyword misses
    from collections import Counter
    missed_counts = Counter(all_missed)
    most_missed = [kw for kw, _ in missed_counts.most_common(5)]

    prompt = f"""
    You are summarizing a mock technical interview for a student preparing for a bank internship.

    Project: {project_analysis['project_name']}

    Full interview transcript:
    {qa_summary}

    Generate a final report. Return ONLY a JSON object:
    {{
        "strong_topics": ["topics where student gave complete, specific answers"],
        "weak_topics": ["topics where student was vague, missed keywords, or skipped"],
        "overall_impression": "2-3 honest sentences summarizing the candidate's overall performance as a real interviewer would see it",
        "top_tip": "the single most important thing they should work on before the real interview"
    }}
    """

    result = json.loads(_generate(prompt))
    result['most_missed_keywords'] = most_missed
    return result

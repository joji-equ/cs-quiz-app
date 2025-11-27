# app.py
import streamlit as st
import pdfplumber
import google.generativeai as genai
import json
import random
import os
import hashlib
from datetime import datetime
import requests
from urllib.parse import urlencode

# ----------------------------
# Load secrets (from Streamlit Cloud or .env)
# ----------------------------
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI")
GOOGLE_API_KEY = os.getenv("GEMINI_API_KEY")

# Validate required secrets
if not all([GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, REDIRECT_URI, GOOGLE_API_KEY]):
    st.error("❌ Missing required secrets. Please configure them in Streamlit Cloud.")
    st.stop()

# Initialize Gemini
try:
    genai.configure(api_key=GOOGLE_API_KEY)
    model = genai.GenerativeModel("gemini-2.5-flash")  # ✅ Fixed model name
except Exception as e:
    st.error(f"Failed to initialize Gemini: {e}")
    st.stop()

# ----------------------------
# Google OAuth Login Logic
# ----------------------------
def login_with_google():
    # Step 1: Handle callback from Google (when ?code=... is in URL)
    if "code" in st.query_params:
        code = st.query_params["code"]
        try:
            # Exchange code for tokens
            token_url = "https://oauth2.googleapis.com/token"
            payload = {
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": REDIRECT_URI
            }
            token_res = requests.post(token_url, data=payload)
            token_res.raise_for_status()
            tokens = token_res.json()

            # Get user info
            user_res = requests.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {tokens['access_token']}"}
            )
            user_res.raise_for_status()
            user_info = user_res.json()

            # Save user session
            st.session_state["logged_in"] = True
            st.session_state["username"] = user_info.get("name", "User")
            st.session_state["user_email"] = user_info.get("email", "")
            st.session_state["picture"] = user_info.get("picture", "")

            # Clear URL params
            st.query_params.clear()
            st.rerun()
        except Exception as e:
            st.error(f"Login failed: {e}")
            return

    # Step 2: Show login button
    auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "response_type": "code",
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "scope": "openid email profile",
        "access_type": "offline",
        "prompt": "select_account"
    })
    st.markdown(f'''
    <div style="text-align:center; margin-top: 2rem;">
        <a href="{auth_url}" target="_self">
            <button style="background-color:#4285F4; color:white; padding:12px 24px; 
                          border:none; border-radius:6px; font-size:16px; cursor:pointer;
                          box-shadow: 0 2px 5px rgba(0,0,0,0.2);">
                🔐 Continue with Google
            </button>
        </a>
    </div>
    ''', unsafe_allow_html=True)

# ----------------------------
# Authentication Gate
# ----------------------------
if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.set_page_config(page_title="Login - CS Quiz Generator", layout="centered")
    st.markdown("<h1 style='text-align: center;'>🧠 CS Quiz Generator</h1>", unsafe_allow_html=True)
    st.markdown("<p style='text-align: center;'>AI-powered quizzes for Computer Science topics</p>", unsafe_allow_html=True)
    login_with_google()
    st.stop()

# ----------------------------
# Logout & User Info in Sidebar
# ----------------------------
with st.sidebar:
    if "picture" in st.session_state and st.session_state["picture"]:
        st.image(st.session_state["picture"], width=40)
    st.write(f"👤 **{st.session_state['username']}**")
    st.caption(f"{st.session_state['user_email']}")
    if st.button("🚪 Logout", use_container_width=True):
        st.session_state.clear()
        st.rerun()
    st.divider()
    st.header("ℹ️ How It Works")
    st.markdown("""
    1. Upload a CS/programming PDF  
    2. AI generates interactive quiz  
    3. Select answers & click **Submit**  
    4. Get instant feedback & score!
    """)

# ----------------------------
# Initialize user-specific history
# ----------------------------
if "quiz_history" not in st.session_state:
    st.session_state.quiz_history = []

# ----------------------------
# Constants
# ----------------------------
CS_TOPICS = [
    "Object-Oriented Programming (OOP) in Java",
    "Software Engineering and Project Management",
    "Fundamentals of Computer Networking (TCP/IP, HTTP)",
    "SQL and Relational Database Design",
    "Introduction to Cloud Computing",
    "Responsive Web Applications",
    "Data Structures: Stacks, Queues, Linked Lists, Infix to Prefix, Infix to Postfix",
    "Automata Theory and Its Applications"
]

# ----------------------------
# Helper Functions (PDF, AI, etc.)
# ----------------------------
def extract_text_from_pdf(pdf_file):
    text = ""
    try:
        with pdfplumber.open(pdf_file) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        return text[:8000]
    except Exception as e:
        st.error(f"Error reading PDF: {e}")
        return ""

def parse_ai_response(response_text):
    try:
        json_str = response_text.strip()
        if "```json" in response_text:
            start = response_text.find("```json") + 7
            end = response_text.find("```", start)
            if end == -1:
                end = len(response_text)
            json_str = response_text[start:end].strip()
        elif "```" in response_text:
            start = response_text.find("```") + 3
            end = response_text.find("```", start)
            if end == -1:
                end = len(response_text)
            json_str = response_text[start:end].strip()

        try:
            parsed = json.loads(json_str)
        except json.JSONDecodeError:
            from json_repair import repair_json
            try:
                repaired = repair_json(json_str, return_objects=True)
                if isinstance(repaired, (dict, list)):
                    parsed = repaired
                else:
                    raise ValueError("Repaired output is not dict/list")
            except Exception:
                st.error("❌ AI returned invalid JSON and auto-repair failed.")
                st.text("Raw AI response:")
                st.code(response_text[:1500])
                return {"questions": []}

        if isinstance(parsed, list):
            return {"questions": parsed}
        elif isinstance(parsed, dict):
            return parsed if "questions" in parsed else {"questions": list(parsed.values()) if parsed else []}
        else:
            return {"questions": []}

    except Exception as e:
        st.error(f"Parsing error: {e}")
        st.code(response_text[:1500])
        return {"questions": []}

def generate_quiz_from_text(text):
    prompt = f"""
You are a precise JSON generator for a quiz app.
Generate 5 Computer Science questions in STRICT, VALID JSON format ONLY.

❗ RULES:
- Output ONLY the JSON. No intro, no explanation, no markdown.
- Use double quotes " for all strings.
- Escape special characters properly.
- Do NOT include trailing commas.
- Close all brackets and braces.

Expected format:
{{
  "questions": [
    {{
      "type": "MCQ",
      "question": "What does CPU stand for?",
      "options": ["A) Central Processing Unit", "B) Computer Personal Unit", "C) Central Process Utility", "D) Core Processing Unit"],
      "answer": "A",
      "difficulty": "Easy",
      "explanation": "CPU stands for Central Processing Unit."
    }},
    {{
      "type": "True/False",
      "question": "Python is a compiled language.",
      "options": ["True", "False"],
      "answer": "False",
      "difficulty": "Easy",
      "explanation": "Python is an interpreted language."
    }}
  ]
}}

Text to base questions on:
{text}
"""
    try:
        response = model.generate_content(prompt, request_options={"timeout": 60})
        return parse_ai_response(response.text)
    except Exception as e:
        st.error(f"AI generation failed: {e}")
        return {"questions": []}

def generate_quiz_from_topic(topic):
    prompt = f"""
You are a precise JSON generator for a quiz app.
Generate 5 Computer Science questions on the topic: "{topic}" in STRICT, VALID JSON format ONLY.

Expected format:
{{
  "questions": [
    {{
      "type": "MCQ",
      "question": "...",
      "options": ["A) ...", "B) ...", "C) ...", "D) ..."],
      "answer": "A",
      "difficulty": "Medium",
      "explanation": "..."
    }},
    {{
      "type": "True/False",
      "question": "...",
      "options": ["True", "False"],
      "answer": "True",
      "difficulty": "Easy",
      "explanation": "..."
    }}
  ]
}}
"""
    try:
        response = model.generate_content(prompt, request_options={"timeout": 60})
        return parse_ai_response(response.text)
    except Exception as e:
        st.error(f"Auto-quiz generation failed: {e}")
        return {"questions": []}

def display_interactive_quiz(quiz_data, key_prefix="quiz", topic="Unknown", quiz_type="Auto"):
    if not isinstance(quiz_data, dict):
        st.error("Internal error: quiz data is not a dictionary.")
        return

    questions = quiz_data.get("questions", [])
    if not questions:
        st.warning("No questions were generated.")
        return

    if f"{key_prefix}_user_answers" not in st.session_state:
        st.session_state[f"{key_prefix}_user_answers"] = [None] * len(questions)
    user_answers = st.session_state[f"{key_prefix}_user_answers"]

    st.session_state[f"{key_prefix}_quiz_data"] = quiz_data

    for i, q in enumerate(questions, 1):
        st.markdown(f"### Question {i} ({q.get('difficulty', 'N/A')})")
        st.write(f"**{q.get('question', 'N/A')}**")

        unique_key = f"{key_prefix}_q{i}"
        options = q.get("options", [])
        
        if q.get("type") == "MCQ" and len(options) == 4:
            index = None
            if user_answers[i-1] in options:
                index = options.index(user_answers[i-1])
            selected = st.radio(
                label=f"Question {i}",
                options=options,
                key=unique_key,
                index=index if index is not None else 0,
                horizontal=True
            )
            user_answers[i-1] = selected

        elif q.get("type") == "True/False":
            current = user_answers[i-1] if user_answers[i-1] in ["True", "False"] else "True"
            selected = st.radio(
                label=f"Question {i}",
                options=["True", "False"],
                key=unique_key,
                index=0 if current == "True" else 1,
                horizontal=True
            )
            user_answers[i-1] = selected
        else:
            st.write("⚠️ Invalid question format.")
        st.divider()

    if st.button(f"✅ Submit Answers", key=f"{key_prefix}_submit", use_container_width=True):
        st.session_state[f"{key_prefix}_submitted"] = True

        # Calculate score
        correct_count = 0
        for i, q in enumerate(questions, 1):
            user_ans = user_answers[i-1]
            correct_ans = q.get("answer", "")
            if user_ans == correct_ans:
                correct_count += 1

        score_str = f"{correct_count}/{len(questions)}"

        # Save to history
        st.session_state.quiz_history.append({
            "type": quiz_type,
            "topic": topic,
            "score": score_str,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M")
        })

    if st.session_state.get(f"{key_prefix}_submitted", False):
        correct_count = 0
        for i, q in enumerate(questions, 1):
            user_ans = user_answers[i-1]
            correct_ans = q.get("answer", "")
            is_correct = (user_ans == correct_ans)

            if is_correct:
                st.success(f"✅ Q{i}: Correct!")
                correct_count += 1
            else:
                st.error(f"❌ Q{i}: Incorrect. Correct answer: **{correct_ans}**")
            
            st.info(f"**Explanation:** {q.get('explanation', 'N/A')}")
            st.divider()

        st.subheader(f"🎉 Your Score: {correct_count}/{len(questions)}")
        if correct_count == len(questions):
            st.balloons()

# ----------------------------
# Sidebar: Quiz History
# ----------------------------
with st.sidebar:
    st.divider()
    st.subheader("📚 Your Quiz History")
    if st.session_state.quiz_history:
        for entry in reversed(st.session_state.quiz_history[-5:]):  # Show last 5
            st.markdown(
                f"""
                **{entry['type']}** | `{entry['score']}`  
                _{entry['topic']}_  
                _{entry['time']}_  
                """
            )
            st.divider()
        if st.button("🗑️ Clear History", use_container_width=True):
            st.session_state.quiz_history = []
            st.rerun()
    else:
        st.info("No quiz attempts yet.")

# ----------------------------
# Main App UI
# ----------------------------
st.set_page_config(page_title="CS Quiz Generator", layout="wide")
st.title("🧠 AI-Powered Computer Science Quiz Generator")
st.markdown("Welcome! Upload a PDF or try a random CS topic quiz below.")

# --- PDF Upload Section ---
st.header("📥 Upload Your CS PDF")
uploaded_file = st.file_uploader("Choose a PDF file (text-based, not scanned)", type="pdf")

if uploaded_file:
    file_hash = hashlib.md5(uploaded_file.read()).hexdigest()[:8]
    uploaded_file.seek(0)
    quiz_key = f"pdf_{file_hash}"

    with st.spinner("Extracting text from PDF..."):
        text = extract_text_from_pdf(uploaded_file)
    
    if text.strip():
        if quiz_key not in st.session_state:
            st.success("✅ PDF processed! Generating quiz...")
            with st.spinner("AI is crafting your quiz..."):
                quiz = generate_quiz_from_text(text)
            st.session_state[quiz_key] = quiz
        else:
            quiz = st.session_state[quiz_key]

        display_interactive_quiz(
            quiz,
            key_prefix=quiz_key,
            topic=f"Uploaded PDF ({file_hash})",
            quiz_type="PDF"
        )
    else:
        st.error("❌ Could not extract text. Please use a text-based PDF.")

# --- Auto-Generated Quiz Section ---
st.header("🎲 Daily CS Quiz (Auto-Generated)")
st.markdown("_New quiz every time you reload the page!_")

if "auto_topic" not in st.session_state:
    st.session_state.auto_topic = random.choice(CS_TOPICS)
    st.session_state.pop("auto_quiz", None)
    st.session_state.pop("auto_submitted", None)
    st.session_state.pop("auto_user_answers", None)

if st.button("🔄 Generate New Topic", use_container_width=True):
    st.session_state.auto_topic = random.choice(CS_TOPICS)
    st.session_state.pop("auto_quiz", None)
    st.session_state.pop("auto_submitted", None)
    st.session_state.pop("auto_user_answers", None)
    st.rerun()

st.subheader(f"Topic: {st.session_state.auto_topic}")

if "auto_quiz" not in st.session_state:
    with st.spinner(f"Generating quiz on '{st.session_state.auto_topic}'..."):
        st.session_state.auto_quiz = generate_quiz_from_topic(st.session_state.auto_topic)

display_interactive_quiz(
    st.session_state.auto_quiz,
    key_prefix="auto",
    topic=st.session_state.auto_topic,
    quiz_type="Auto"
)
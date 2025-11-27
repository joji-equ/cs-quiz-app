# app.py
import streamlit as st
import pdfplumber
import google.generativeai as genai
import json
import random
import os
import hashlib
from dotenv import load_dotenv
from json_repair import repair_json

# ----------------------------
# Configuration
# ----------------------------
load_dotenv()
GOOGLE_API_KEY = os.getenv("GEMINI_API_KEY")

if not GOOGLE_API_KEY:
    st.error("❌ GEMINI_API_KEY not found in .env file!")
    st.stop()

try:
    genai.configure(api_key=GOOGLE_API_KEY)
    model = genai.GenerativeModel("gemini-2.5-flash")
except Exception as e:
    st.error(f"Failed to initialize Gemini: {e}")
    st.stop()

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
# Helper Functions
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

def display_interactive_quiz(quiz_data, key_prefix="quiz"):
    if not isinstance(quiz_data, dict):
        st.error("Internal error: quiz data is not a dictionary.")
        return

    questions = quiz_data.get("questions", [])
    if not questions:
        st.warning("No questions were generated.")
        return

    # Initialize user answers in session_state if not present
    if f"{key_prefix}_user_answers" not in st.session_state:
        st.session_state[f"{key_prefix}_user_answers"] = [None] * len(questions)
    user_answers = st.session_state[f"{key_prefix}_user_answers"]

    # Store question data in session state for submission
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

    # Submit button
    if st.button(f"✅ Submit Answers ({key_prefix.replace('_', ' ').title()})", key=f"{key_prefix}_submit"):
        st.session_state[f"{key_prefix}_submitted"] = True

    # Show feedback if submitted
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
# Streamlit UI
# ----------------------------
st.set_page_config(page_title="CS Quiz Generator", layout="wide")
st.title("🧠 AI-Powered Computer Science Quiz Generator")
st.markdown("Upload a PDF or try a random CS topic quiz below!")

st.sidebar.header("ℹ️ How It Works")
st.sidebar.markdown("""
1. Upload a CS/programming PDF  
2. AI generates interactive quiz  
3. Select answers & click **Submit**  
4. Get instant feedback!
""")

# --- PDF Upload Section ---
st.header("📥 Upload Your CS PDF")
uploaded_file = st.file_uploader("Choose a PDF file (text-based, not scanned)", type="pdf")

if uploaded_file:
    # Optional: Use file hash to avoid state collision on new uploads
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

        display_interactive_quiz(quiz, key_prefix=quiz_key)
    else:
        st.error("❌ Could not extract text. Please use a text-based PDF.")

# --- Auto-Generated Quiz Section ---
st.header("🎲 Daily CS Quiz")
st.markdown("Try our daily quizzies and test your knowledge")

if "auto_topic" not in st.session_state:
    st.session_state.auto_topic = random.choice(CS_TOPICS)
    st.session_state.pop("auto_quiz", None)  # Force regen on new topic

if st.button("🔄 Generate New Topic"):
    st.session_state.auto_topic = random.choice(CS_TOPICS)
    st.session_state.pop("auto_quiz", None)
    st.session_state.pop("auto_submitted", None)
    st.session_state.pop("auto_user_answers", None)
    st.rerun()

st.subheader(f"Topic: {st.session_state.auto_topic}")

if "auto_quiz" not in st.session_state:
    with st.spinner(f"Generating quiz on '{st.session_state.auto_topic}'..."):
        st.session_state.auto_quiz = generate_quiz_from_topic(st.session_state.auto_topic)

display_interactive_quiz(st.session_state.auto_quiz, key_prefix="auto")
from flask import Flask, render_template, request
from pypdf import PdfReader
from groq import Groq
from dotenv import load_dotenv
import os
import re
import sqlite3

load_dotenv()

client = Groq(
    api_key=os.getenv("GROQ_API_KEY")
)

app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

generated_questions = ""

def extract_resume_text(filepath):
    reader = PdfReader(filepath)

    text = ""

    for page in reader.pages:
        page_text = page.extract_text()

        if page_text:
            text += page_text + "\n"

    return text


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/upload", methods=["POST"])
def upload():

    resume = request.files["resume"]
    job_description = request.form["job_description"].strip()

    filepath = os.path.join(
        app.config["UPLOAD_FOLDER"],
        resume.filename
    )

    # Save uploaded file
    resume.save(filepath)

    # Extract resume text
    resume_text = extract_resume_text(filepath)

    # Generate interview questions
    questions = generate_questions(
        resume_text,
        job_description
    )
    global generated_questions
    generated_questions = questions 


    return render_template(
    "questions.html",
    questions=questions
    )

@app.route("/evaluate", methods=["POST"])
def evaluate():

    answers = []

    for key in request.form:
        answers.append(request.form[key])

    combined_answers = "\n".join(answers)

    feedback = evaluate_answers(
    generated_questions,
    combined_answers
)

    score_match = re.search(
    r"SCORE:\s*([0-9]+(?:\.[0-9]+)?)",
    feedback
)

    score = score_match.group(1) if score_match else "N/A"

    strengths_match = re.search(
    r"STRENGTHS:(.*?)WEAKNESSES:",
    feedback,
    re.DOTALL
)

    weaknesses_match = re.search(
    r"WEAKNESSES:(.*?)SUGGESTIONS:",
    feedback,
    re.DOTALL
)

    suggestions_match = re.search(
    r"SUGGESTIONS:(.*)",
    feedback,
    re.DOTALL
)

    strengths = strengths_match.group(1).strip() if strengths_match else ""
    weaknesses = weaknesses_match.group(1).strip() if weaknesses_match else ""
    suggestions = suggestions_match.group(1).strip() if suggestions_match else ""

    conn = sqlite3.connect("interviews.db")
    cursor = conn.cursor()

    cursor.execute("""
    INSERT INTO interviews
    (score, strengths, weaknesses, suggestions)
    VALUES (?, ?, ?, ?)
    """, (
    score,
    strengths,
    weaknesses,
    suggestions
))

    conn.commit()
    conn.close()

    return render_template(
    "results.html",
    score=score,
    strengths=strengths,
    weaknesses=weaknesses,
    suggestions=suggestions
)

def generate_questions(resume_text, job_description):

    prompt = f"""
You are an expert interviewer.

Candidate Resume:
{resume_text}

Job Description:
{job_description}

Generate:
- 5 behavioural interview questions
- 5 technical interview questions

Return them as a numbered list.
"""

    response = client.chat.completions.create(
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ],
        model="llama-3.3-70b-versatile"
    )

    return response.choices[0].message.content


def evaluate_answers(questions, answers):

    prompt = f"""
You are an expert interviewer.

Interview Questions:
{questions}

Candidate Answers:
{answers}

Return your response in EXACTLY the following format:

SCORE:
...

STRENGTHS:
1. ...
2. ...
2. ...

WEAKNESSES:
1. ...
2. ...
3. ...

SUGGESTIONS:
1. ...
2. ...
3. ...

Do not use markdown.
Do not use #, ##, *, or **.
Do not add any extra sections.
"""
    
    response = client.chat.completions.create(
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                model="llama-3.3-70b-versatile"
            )


    return response.choices[0].message.content


def init_db():
    conn = sqlite3.connect("interviews.db")

    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS interviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        score REAL,
        strengths TEXT,
        weaknesses TEXT,
        suggestions TEXT
    )
    """)

    conn.commit()
    conn.close()

@app.route("/history")
def history():

    conn = sqlite3.connect("interviews.db")
    cursor = conn.cursor()

    cursor.execute("""
    SELECT date, score
    FROM interviews
    ORDER BY date DESC
    """)

    interviews = cursor.fetchall()

    conn.close()

    return render_template(
        "history.html",
        interviews=interviews
    )

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
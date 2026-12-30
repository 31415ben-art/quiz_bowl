import json
import random
import re
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from groq import Groq

load_dotenv(Path(__file__).with_name(".env"))
app = Flask(__name__)
SAMPLES = Path(__file__).with_name("samples.json")

# Random directions so the model brainstorms somewhere new each time
AREAS = {
    "Science": ["biology", "chemistry", "physics", "astronomy", "earth science", "math", "computer science", "engineering"],
    "History": ["American", "European", "Asian", "African", "Latin American", "ancient", "medieval"],
    "Literature": ["American", "British", "European", "world", "drama", "poetry", "novels", "short stories"],
    "Fine Arts": ["painting", "sculpture", "architecture", "classical music", "jazz", "opera", "dance", "film"],
    "Geography": ["rivers and lakes", "mountains", "cities", "islands", "countries", "deserts"],
    "Mythology": ["Greek", "Norse", "Egyptian", "Hindu", "Mesoamerican", "Japanese", "Celtic", "African"],
}
ANGLES = ["people", "places or objects", "processes or events", "concepts", "named works or discoveries"]


def normalize(answer):
    text = re.sub(r"<[^>]*>", "", str(answer))
    return re.sub(r"[^a-z0-9]", "", re.split(r"[\[(]", text)[0].lower())


PROMPT = """You write quiz bowl tossup questions.
Match the style, difficulty and clue order (hardest to easiest) of the samples.
Write a new, factually accurate question; don't copy or reword a sample.
Reply with only JSON: {"question": "...", "answer": "...", "category": "..."}
In "answer", wrap the required part in <u></u> tags."""


@app.route("/")
def home():
    return render_template("index (2).html")


@app.route("/ai")
def ai_mode():
    return render_template("ai.html")


@app.post("/api/generate")
def generate():
    body = request.get_json(silent=True) or {}
    category = body.get("category")
    user_prompt = str(body.get("prompt", "")).strip()[:500]
    level = {"1": "middle school", "3": "high school", "7": "college"}.get(
        str(body.get("difficulty")), "high school")
    try:
        samples = json.loads(SAMPLES.read_text(encoding="utf-8"))
        # Prefer samples from this category; otherwise use any for style
        samples = [s for s in samples if s["category"] == category] or samples
        if not samples:
            return jsonify(error="samples.json is empty"), 404

        examples = random.sample(samples, min(5, len(samples)))
        used = {normalize(x) for x in body.get("avoid", [])[-500:]}
        used |= {normalize(x["answer"]) for x in examples}
        client = Groq()  # reads GROQ_API_KEY

        def ask(system, user):
            response = client.chat.completions.create(
                model="openai/gpt-oss-120b",
                temperature=1.2,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
            )
            return response.choices[0].message.content

        # Step 1: the model invents many possible answers
        area = random.choice(AREAS.get(category, [category or "any subject"]))
        ideas = ask(
            "Brainstorm quiz bowl answers. Reply with only a JSON array of 25 short strings. "
            "Mix well-known and less obvious ones.",
            f"Category: {category or 'any'}\nFocus: {area}, especially {random.choice(ANGLES)}\n"
            f"Level: {level}\nRequest (overrides the focus): {user_prompt or 'none'}")
        ideas = json.loads(ideas[ideas.find("["):ideas.rfind("]") + 1])
        fresh = [str(x) for x in ideas if normalize(x) not in used]
        if not fresh:
            raise ValueError("No new ideas")

        # Step 2: Python picks one at random, then the model writes the question
        target = random.choice(fresh)
        text = ask(PROMPT,
                   f"Category: {category or 'any'}\nLevel: {level}\nRequest: {user_prompt or 'none'}\n"
                   f"The answer must be: {target}\nSamples (style only):\n{json.dumps(examples)}")
        result = json.loads(text[text.find("{"):text.rfind("}") + 1])
        if not all(k in result for k in ("question", "answer", "category")):
            raise ValueError("Missing fields")
        if normalize(result["answer"]) in used:
            raise ValueError("Repeated answer")
        return jsonify(result)
    except Exception:
        app.logger.exception("Question generation failed")
        return jsonify(error="Could not generate a question"), 502


if __name__ == "__main__":
    app.run(debug=True)
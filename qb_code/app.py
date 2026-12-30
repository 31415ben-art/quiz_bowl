import json
import random
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from groq import Groq

load_dotenv(Path(__file__).with_name(".env"))
app = Flask(__name__)
SAMPLES = Path(__file__).with_name("samples.json")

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
        avoid = [str(a)[:80] for a in body.get("avoid", [])][-50:]
        avoid += [x["answer"] for x in examples]
        ban = "DO NOT MAKE A QUESTION WHERE THE ANSWER IS: " + "; ".join(avoid)

        client = Groq()  # reads GROQ_API_KEY
        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {"role": "system", "content": ban + "\n\n" + PROMPT},
                {"role": "user", "content":
                    f"Category: {category or 'any'}\nLevel: {level}\nRequest: {user_prompt or 'none'}\nSamples:\n{json.dumps(examples)}"},
            ],
        )
        text = response.choices[0].message.content
        result = json.loads(text[text.find("{"):text.rfind("}") + 1])
        if not all(k in result for k in ("question", "answer", "category")):
            raise ValueError("Missing fields")
        return jsonify(result)
    except Exception:
        app.logger.exception("Question generation failed")
        return jsonify(error="Could not generate a question"), 502


if __name__ == "__main__":
    app.run(debug=True)
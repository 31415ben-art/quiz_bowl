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

ANSWERS = json.loads(Path(__file__).with_name("combined_categorized.json").read_text(encoding="utf-8"))
# How far down each subcategory's ranking to go, by difficulty
MAX_RANK = {"1": 60, "3": 150, "7": 500}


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
    level = {
        "1": "middle school: 3-4 short sentences, familiar clues, an easy final clue",
        "3": "high school: 4-5 sentences, moderately hard early clues, a clear final clue",
        "7": "college: 5-7 sentences, obscure and specific early clues, only the last one well known",
    }.get(str(body.get("difficulty")), "high school")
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
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
            )
            return response.choices[0].message.content

        # Weighted random pick: frequent answers come up more often
        max_rank = MAX_RANK.get(str(body.get("difficulty")), 150)
        pool = [x for x in ANSWERS
                if category in (None, "", x["category"], x["subcategory"])
                and x["rank"] <= max_rank and normalize(x["answer"]) not in used]
        if not pool:
            return jsonify(error="No unused answers left for this category"), 404
        target = random.choices(pool, weights=[x["frequency"] for x in pool])[0]["answer"]

        text = ask(PROMPT,
                   f"Category: {category or 'any'}\nLevel: {level}\nRequest: {user_prompt or 'none'}\n"
                   f"The answer must be: {target}\nSamples (style only):\n{json.dumps(examples)}")
        result = json.loads(text[text.find("{"):text.rfind("}") + 1])
        if not all(k in result for k in ("question", "answer", "category")):
            raise ValueError("Missing fields")
        if normalize(result["answer"]) != normalize(target):
            result["answer"] = f"<u>{target}</u>"
        return jsonify(result)
    except Exception:
        app.logger.exception("Question generation failed")
        return jsonify(error="Could not generate a question"), 502


if __name__ == "__main__":
    app.run(debug=True)
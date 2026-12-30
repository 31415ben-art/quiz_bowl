"""Show the prompt app.py would send to Groq. No API call, no key needed."""
from types import SimpleNamespace

import app

# What ai.html sends: change these to try other settings
REQUEST = {
    "category": "Science",   # a checked category
    "difficulty": "3",       # 1, 3 or 7
    "prompt": "focus on thermodynamics",  # your prompt box
    "avoid": ["entropy", "Carnot cycle"],  # previous answers
}


class FakeGroq:
    def __init__(self):
        self.chat = SimpleNamespace(completions=self)

    def create(self, model, messages, **kwargs):
        print("MODEL:", model)
        for m in messages:
            print(f"\n----- {m['role'].upper()} -----\n{m['content']}")
        reply = '{"question": "test", "answer": "test", "category": "test"}'
        message = SimpleNamespace(content=reply)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


app.Groq = FakeGroq
res = app.app.test_client().post("/api/generate", json=REQUEST)
print("\nSTATUS:", res.status_code)

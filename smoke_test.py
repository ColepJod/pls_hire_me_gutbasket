# smoke_test.py: one call to MODEL_DEV, printing the reply and the whole usage object (S1).
import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()
response = Groq().chat.completions.create(
    model=os.environ["MODEL_DEV"],
    messages=[{"role": "user", "content": "Say hello to a coffee lover in one short sentence."}],
    reasoning_effort=os.environ["REASONING_EFFORT"],
    include_reasoning=False,
    max_completion_tokens=int(os.environ["MAX_COMPLETION_TOKENS"]),
)
print("reply:", response.choices[0].message.content)
print("finish_reason:", response.choices[0].finish_reason)
print(response.usage.model_dump_json(indent=2))

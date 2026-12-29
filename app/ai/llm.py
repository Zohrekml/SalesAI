from openai import OpenAI

from app.ai.usage import record_usage
from app.config import settings

client = OpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url)


def complete(system_prompt: str, history: list[dict], user_message: str) -> str:
    """Plain chat completion — no tool-calling. The orchestrator graph decides which tool to run
    and what data to retrieve *before* calling this; the model only ever sees already-retrieved
    structured context and phrases a reply or classifies an intent. It cannot query the database
    itself, by construction."""
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_message})

    response = client.chat.completions.create(
        model=settings.chat_model,
        messages=messages,
        temperature=0.7,
    )
    record_usage(settings.chat_model, response.usage)
    return (response.choices[0].message.content or "").strip()

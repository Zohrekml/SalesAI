from openai import OpenAI

from app.config import settings

client = OpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url)


def chat_completion(system_prompt: str, history: list[dict], user_message: str) -> str:
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_message})

    response = client.chat.completions.create(
        model=settings.chat_model,
        messages=messages,
        temperature=0.7,
    )
    return response.choices[0].message.content.strip()

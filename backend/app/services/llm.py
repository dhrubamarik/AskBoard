import logging
from groq import Groq
from ..config import settings

logger = logging.getLogger(__name__)

def get_client() -> Groq | None:
    if not settings.groq_api_key:
        return None
    try:
        return Groq(api_key=settings.groq_api_key)
    except Exception:
        return None

def chat_json(system_prompt: str, user_prompt: str) -> str | None:
    client = get_client()
    if not client:
        return None
    
    model = settings.groq_model or "llama-3.1-8b-instant"
    
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,
            response_format={"type": "json_object"},
            timeout=15,
        )
        return response.choices[0].message.content
    except Exception as e:
        logger.error(f"Groq API error: {str(e)}")
        return None

def chat_text(system_prompt: str, user_prompt: str) -> str | None:
    client = get_client()
    if not client:
        return None
    
    model = settings.groq_model or "llama-3.3-70b-versatile"
    
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,
            timeout=20,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        import logging
        logging.error(f"Groq API error: {str(e)}")
        return None
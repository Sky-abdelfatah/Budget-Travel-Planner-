import os
import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator

app = FastAPI(title='Trip Draft backend - Week 5 demo')

SYSTEM = ('You are Trip Draft, a budget travel assistant for Egypt. '
          'This demo has no dataset: do not state prices or name specific places. '
          'Reply briefly and ask for destination, duration, budget in EGP, and interests.')


class ChatRequest(BaseModel):
    message: str = Field(..., max_length=2000)

    @field_validator('message')
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError('message must not be empty')
        return v


class ChatResponse(BaseModel):
    reply: str
    model: str
    source: str = 'live_model_api'


@app.get('/health')
def health():
    return {
        'status': 'ok',
        'api_key_configured': bool(os.getenv('GEMINI_API_KEY')),
        'model_configured': bool(os.getenv('LLM_MODEL')),
    }


@app.post('/chat', response_model=ChatResponse)
async def chat(req: ChatRequest):
    key = os.getenv('GEMINI_API_KEY')
    model = os.getenv('LLM_MODEL')
    if not key or not model:
        raise HTTPException(503, 'Model not configured. Set GEMINI_API_KEY and LLM_MODEL.')
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
    payload = {
        'system_instruction': {'parts': [{'text': SYSTEM}]},
        'contents': [{'role': 'user', 'parts': [{'text': req.message}]}],
        'generationConfig': {'maxOutputTokens': 1000},
    }
    headers = {'x-goog-api-key': key, 'content-type': 'application/json'}
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.post(url, json=payload, headers=headers)
    except httpx.TimeoutException:
        raise HTTPException(504, 'The model took too long to respond. Please try again.')
    except httpx.RequestError:
        raise HTTPException(502, 'Could not reach the model service.')
    if r.status_code != 200:
        raise HTTPException(502, f'Model service returned an error (status {r.status_code}).')
    try:
        parts = r.json()['candidates'][0]['content']['parts']
        text = ''.join(p.get('text', '') for p in parts)
    except (KeyError, IndexError, TypeError):
        raise HTTPException(502, 'Unexpected response from the model.')
    if not text:
        raise HTTPException(502, 'The model returned an empty response.')
    return ChatResponse(reply=text, model=model)
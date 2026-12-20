import asyncio

from app import config

EMBED_TIMEOUT_S = 20

if config.GEMINI_API_KEY:
    EMBEDDING_PROVIDER = "gemini"
    EMBEDDING_MODEL = "models/gemini-embedding-001"
    EMBEDDING_DIM = 3072
elif config.OPENAI_API_KEY:
    EMBEDDING_PROVIDER = "openai"
    EMBEDDING_MODEL = "text-embedding-3-small"
    EMBEDDING_DIM = 1536
else:
    EMBEDDING_PROVIDER = None
    EMBEDDING_MODEL = None
    EMBEDDING_DIM = 0


async def embed_text(text: str) -> list[float]:
    if EMBEDDING_PROVIDER == "gemini":
        import google.generativeai as genai

        genai.configure(api_key=config.GEMINI_API_KEY)
        result = await asyncio.to_thread(
            genai.embed_content,
            model=EMBEDDING_MODEL,
            content=text,
            request_options={"timeout": EMBED_TIMEOUT_S},
        )
        return result["embedding"]

    if EMBEDDING_PROVIDER == "openai":
        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=config.OPENAI_API_KEY,
            base_url=config.OPENAI_BASE_URL,
            timeout=EMBED_TIMEOUT_S,
        )
        response = await client.embeddings.create(model=EMBEDDING_MODEL, input=text)
        return response.data[0].embedding

    raise RuntimeError(
        "No embedding provider configured — set GEMINI_API_KEY or OPENAI_API_KEY"
    )

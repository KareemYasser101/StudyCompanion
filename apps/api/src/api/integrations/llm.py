from typing import Any

from api.core.config import settings


def get_chat_model(**kwargs: Any) -> Any:
    """Lazily instantiate the configured LangChain chat model from environment settings."""
    if not settings.llm_provider or not settings.llm_model:
        raise RuntimeError("LLM_PROVIDER and LLM_MODEL must be configured before calling the LLM.")
    if not settings.llm_api_key:
        raise RuntimeError("LLM_API_KEY must be configured before calling the LLM.")

    from langchain.chat_models import init_chat_model

    return init_chat_model(
        model=settings.llm_model,
        model_provider=settings.llm_provider,
        api_key=settings.llm_api_key,
        **kwargs,
    )


def get_embeddings(**kwargs: Any) -> Any:
    """Lazily instantiate the configured LangChain embeddings model from environment settings."""
    if settings.embedding_provider.strip().lower() == "fake":
        from langchain_core.embeddings import DeterministicFakeEmbedding

        return DeterministicFakeEmbedding(size=settings.embedding_dim)

    if not settings.embedding_provider or not settings.embedding_model:
        raise RuntimeError(
            "EMBEDDING_PROVIDER and EMBEDDING_MODEL must be configured before generating embeddings."
        )
    if not settings.llm_api_key:
        raise RuntimeError("LLM_API_KEY must be configured before generating embeddings.")

    from langchain.embeddings import init_embeddings

    return init_embeddings(
        model=settings.embedding_model,
        provider=settings.embedding_provider,
        api_key=settings.llm_api_key,
        **kwargs,
    )

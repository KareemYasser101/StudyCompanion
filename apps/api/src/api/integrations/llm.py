import re
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from api.core.config import settings

_SOURCE_BLOCK_RE = re.compile(r"\[(S\d+)\][^\n]*\n([^\n]+)")


class _FakeStudyChatModel(BaseChatModel):
    """Deterministic offline chat model used only when LLM_PROVIDER=fake."""

    model_name: str = "fake"

    @property
    def _llm_type(self) -> str:
        return "fake-study-chat"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        joined = "\n".join(
            msg.content if isinstance(msg.content, str) else str(msg.content)
            for msg in messages
        )
        match = _SOURCE_BLOCK_RE.search(joined)
        if not match:
            text = "NOT_FOUND"
        else:
            label = match.group(1)
            excerpt = match.group(2).strip()[:280]
            text = f"Based on your study materials [{label}]: {excerpt}"
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])


class _GoogleEmbeddingsAdapter(Embeddings):
    """Wraps GoogleGenerativeAIEmbeddings to enforce configured output dimensionality."""

    def __init__(self, inner: Embeddings, output_dimensionality: int) -> None:
        self._inner = inner
        self._output_dimensionality = output_dimensionality

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._inner.embed_documents(  # type: ignore[call-arg]
            texts,
            output_dimensionality=self._output_dimensionality,
        )

    def embed_query(self, text: str) -> list[float]:
        return self._inner.embed_query(  # type: ignore[call-arg]
            text,
            output_dimensionality=self._output_dimensionality,
        )


def get_chat_model(**kwargs: Any) -> BaseChatModel:
    """Lazily instantiate the configured LangChain chat model from environment settings."""
    provider = settings.llm_provider.strip().lower()
    if provider == "fake":
        return _FakeStudyChatModel(model_name=settings.llm_model or "fake")

    if not provider or not settings.llm_model:
        raise RuntimeError("LLM_PROVIDER and LLM_MODEL must be configured before calling the LLM.")
    if not settings.llm_api_key:
        raise RuntimeError("LLM_API_KEY must be configured before calling the LLM.")

    from langchain.chat_models import init_chat_model

    init_kwargs: dict[str, Any] = dict(kwargs)
    init_kwargs.setdefault("max_retries", 2)
    if provider == "google_genai":
        init_kwargs.setdefault("google_api_key", settings.llm_api_key)
        init_kwargs.setdefault("timeout", settings.llm_timeout_seconds)
    elif provider == "openai":
        init_kwargs.setdefault("api_key", settings.llm_api_key)
        init_kwargs.setdefault("request_timeout", settings.llm_timeout_seconds)
    else:
        init_kwargs.setdefault("api_key", settings.llm_api_key)

    if provider == "groq":
        init_kwargs.setdefault("base_url", "https://api.groq.com/openai/v1")
        provider = "openai"

    return init_chat_model(  # type: ignore[return-value]
        model=settings.llm_model,
        model_provider=provider,
        **init_kwargs,
    )


def get_embeddings(**kwargs: Any) -> Embeddings:
    """Lazily instantiate the configured LangChain embeddings model from environment settings."""
    provider = settings.embedding_provider.strip().lower()
    if provider == "fake":
        from langchain_core.embeddings import DeterministicFakeEmbedding

        return DeterministicFakeEmbedding(size=settings.embedding_dim)

    if not provider or not settings.embedding_model:
        raise RuntimeError(
            "EMBEDDING_PROVIDER and EMBEDDING_MODEL must be configured before generating embeddings."
        )
    embedding_api_key = settings.embedding_api_key or settings.llm_api_key
    if not embedding_api_key:
        raise RuntimeError(
            "EMBEDDING_API_KEY or LLM_API_KEY must be configured before generating embeddings."
        )

    from langchain.embeddings import init_embeddings

    init_kwargs: dict[str, Any] = dict(kwargs)
    if provider == "google_genai":
        init_kwargs.setdefault("google_api_key", embedding_api_key)
        model = init_embeddings(
            model=settings.embedding_model,
            provider=provider,
            **init_kwargs,
        )
        return _GoogleEmbeddingsAdapter(model, output_dimensionality=settings.embedding_dim)

    init_kwargs.setdefault("api_key", embedding_api_key)
    if provider == "openai" and settings.embedding_model.startswith("text-embedding-3-"):
        init_kwargs.setdefault("dimensions", settings.embedding_dim)

    return init_embeddings(
        model=settings.embedding_model,
        provider=provider,
        **init_kwargs,
    )

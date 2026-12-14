from typing import Any
from unittest.mock import MagicMock

import pytest
from pydantic import Field, ValidationError

from app.retrievers import registry
from app.retrievers.registry import build_retriever, register
from app.retrievers.strategies import bm25, hybrid
from app.retrievers.strategies.bm25 import BM25Params
from app.retrievers.strategies.hybrid import HybridParams
from app.retrievers.strategies.top_k import TopKParams
from app.retrievers.types import RetrievedChunk, RetrieverParams

CONN = MagicMock(name="conn")
QUERY = "what is the Higgs mass?"


class AlphaParams(RetrieverParams):
    a: int = 1
    b: int = 2


class BetaParams(RetrieverParams):
    c: int = Field(default=3, ge=0, le=100)
    d: str = "four"


@pytest.fixture
def fake_registry(monkeypatch: pytest.MonkeyPatch) -> dict[str, MagicMock]:
    """Replace the real registry with two fake retrievers; return their mocks by name."""
    alpha = MagicMock(name="alpha", return_value=[])
    beta = MagicMock(name="beta", return_value=[])
    monkeypatch.setattr(
        registry,
        "RETRIEVERS",
        {"alpha": register(alpha, AlphaParams), "beta": register(beta, BetaParams)},
    )
    monkeypatch.setattr(registry, "DEFAULT_RETRIEVER", "alpha")
    return {"alpha": alpha, "beta": beta}


def test_no_retriever_uses_default_with_default_params(fake_registry: dict[str, MagicMock]):
    build_retriever()(CONN, QUERY)

    fake_registry["alpha"].assert_called_once_with(CONN, QUERY, AlphaParams(a=1, b=2))
    fake_registry["beta"].assert_not_called()


def test_no_retriever_with_params_applies_them_to_default(fake_registry: dict[str, MagicMock]):
    build_retriever(params={"b": 20})(CONN, QUERY)

    fake_registry["alpha"].assert_called_once_with(CONN, QUERY, AlphaParams(a=1, b=20))


def test_retriever_without_params_uses_its_defaults(fake_registry: dict[str, MagicMock]):
    build_retriever("beta")(CONN, QUERY)

    fake_registry["beta"].assert_called_once_with(CONN, QUERY, BetaParams(c=3, d="four"))
    fake_registry["alpha"].assert_not_called()


@pytest.mark.parametrize("params", [None, {}])
def test_retriever_with_none_or_empty_params_uses_its_defaults(
    fake_registry: dict[str, MagicMock], params: dict[str, Any] | None
):
    build_retriever("beta", params)(CONN, QUERY)

    fake_registry["beta"].assert_called_once_with(CONN, QUERY, BetaParams(c=3, d="four"))


def test_retriever_with_one_param_overrides_only_that_one(fake_registry: dict[str, MagicMock]):
    build_retriever("beta", {"c": 30})(CONN, QUERY)

    fake_registry["beta"].assert_called_once_with(CONN, QUERY, BetaParams(c=30, d="four"))


def test_retriever_with_all_params_uses_them_all(fake_registry: dict[str, MagicMock]):
    build_retriever("beta", {"c": 30, "d": "forty"})(CONN, QUERY)

    fake_registry["beta"].assert_called_once_with(CONN, QUERY, BetaParams(c=30, d="forty"))


def test_numeric_string_param_is_coerced(fake_registry: dict[str, MagicMock]):
    build_retriever("beta", {"c": "30"})(CONN, QUERY)

    fake_registry["beta"].assert_called_once_with(CONN, QUERY, BetaParams(c=30))


def test_overrides_do_not_change_registered_defaults(fake_registry: dict[str, MagicMock]):
    build_retriever("beta", {"c": 30})
    build_retriever("beta")(CONN, QUERY)

    fake_registry["beta"].assert_called_once_with(CONN, QUERY, BetaParams(c=3, d="four"))


def test_errors_are_raised_when_building_not_when_retrieving(
    fake_registry: dict[str, MagicMock],
):
    with pytest.raises(ValidationError):
        build_retriever("beta", {"c": "abc"})

    fake_registry["beta"].assert_not_called()


def test_unknown_retriever_raises(fake_registry: dict[str, MagicMock]):
    with pytest.raises(ValueError, match="Unknown retriever 'gamma'"):
        build_retriever("gamma")


def _error_locs_and_types(exc: pytest.ExceptionInfo[ValidationError]) -> list[tuple[Any, str]]:
    return [(err["loc"], err["type"]) for err in exc.value.errors()]


@pytest.mark.parametrize(
    ("name", "params", "expected"),
    [
        pytest.param("beta", {"c": 30, "z": 1}, [(("z",), "extra_forbidden")], id="unknown"),
        pytest.param("beta", {"a": 1}, [(("a",), "extra_forbidden")], id="other-retrievers"),
        pytest.param(None, {"c": 3}, [(("c",), "extra_forbidden")], id="unknown-on-default"),
        pytest.param("beta", {"c": "abc"}, [(("c",), "int_parsing")], id="wrong-type"),
        pytest.param("beta", {"c": 1.5}, [(("c",), "int_from_float")], id="fractional-int"),
        pytest.param("beta", {"c": -1}, [(("c",), "greater_than_equal")], id="below-min"),
        pytest.param("beta", {"c": 101}, [(("c",), "less_than_equal")], id="above-max"),
        pytest.param(
            "beta",
            {"c": "abc", "z": 1},
            [(("c",), "int_parsing"), (("z",), "extra_forbidden")],
            id="reports-every-error",
        ),
    ],
)
def test_invalid_params_raise(
    fake_registry: dict[str, MagicMock],
    name: str | None,
    params: dict[str, Any],
    expected: list[tuple[Any, str]],
):
    with pytest.raises(ValidationError) as exc:
        build_retriever(name, params)

    assert _error_locs_and_types(exc) == expected


def test_real_registry_default_is_registered():
    assert registry.DEFAULT_RETRIEVER in registry.RETRIEVERS


@pytest.mark.parametrize("params_model", [TopKParams, BM25Params, HybridParams])
@pytest.mark.parametrize("k", [0, 51, "abc"])
def test_rejects_bad_k(params_model: type[RetrieverParams], k: Any):
    with pytest.raises(ValidationError):
        params_model.model_validate({"k": k})


@pytest.mark.parametrize("params_model", [TopKParams, BM25Params, HybridParams])
def test_default_k(params_model: type[TopKParams | BM25Params | HybridParams]):
    assert params_model().k == 5


def test_bm25_runs_its_query_and_maps_rows(monkeypatch: pytest.MonkeyPatch):
    run_query = MagicMock(return_value=[(7, 42, "chunk text", "A title", 3.5)])
    monkeypatch.setattr(bm25, "run_query", run_query)

    chunks = build_retriever("bm25", {"k": 3})(CONN, QUERY)

    run_query.assert_called_once_with(CONN, "bm25_chunks", {"query": QUERY, "k": 3})
    assert chunks == [RetrievedChunk(7, 42, "chunk text", "A title", 3.5)]


def test_hybrid_rejects_fewer_candidates_than_k():
    with pytest.raises(ValidationError, match="candidates"):
        HybridParams(k=10, candidates=5)


def test_hybrid_embeds_query_runs_its_query_and_maps_rows(monkeypatch: pytest.MonkeyPatch):
    run_query = MagicMock(return_value=[(7, 42, "chunk text", "A title", 0.03)])
    monkeypatch.setattr(hybrid, "run_query", run_query)
    monkeypatch.setattr(hybrid, "generate_embedding", MagicMock(return_value=[0.1, 0.2]))

    chunks = build_retriever("hybrid", {"k": 3, "candidates": 20, "rrf_k": 10})(CONN, QUERY)

    run_query.assert_called_once_with(
        CONN,
        "hybrid_chunks",
        {
            "embedding": "[0.1,0.2]",
            "embedding_model": hybrid.EMBEDDING_MODEL,
            "query": QUERY,
            "candidates": 20,
            "rrf_k": 10,
            "k": 3,
        },
    )
    assert chunks == [RetrievedChunk(7, 42, "chunk text", "A title", 0.03)]

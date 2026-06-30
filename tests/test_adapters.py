import pytest

from atlas.adapters.llm.stub_llm import StubLLM
from atlas.adapters.memory.inmemory import InMemoryStore
from atlas.adapters.memory.sqlite import SQLiteStore
from atlas.adapters.retrieval.bm25 import BM25Retriever
from atlas.adapters.retrieval.dense import DenseRetriever
from atlas.adapters.retrieval.hybrid import HybridRetriever, rrf_fuse
from atlas.adapters.retrieval.sql import SQLRetriever
from atlas.adapters.tools.mcp_registry import GuardedSQLTool, ToolRegistry
from atlas.domain.models import Citation

DOCS = "data/policy_docs"
WAREHOUSE = "data/freight.duckdb"


def test_stub_llm_deterministic():
    llm = StubLLM()
    a = llm.complete("EVIDENCE:\n[x] detention 65 per hour\n\nQUESTION: detention cost?", model="m")
    b = llm.complete("EVIDENCE:\n[x] detention 65 per hour\n\nQUESTION: detention cost?", model="m")
    assert a.text == b.text
    assert llm.embed(["hi"], model="e") == llm.embed(["hi"], model="e")


def test_dense_retriever_finds_detention():
    r = DenseRetriever(StubLLM(), DOCS, "text-embedding-3-small")
    cits = r.retrieve("detention billing free hours", k=3)
    assert cits
    assert any("detention" in c.snippet.lower() for c in cits)


def test_bm25_retriever_finds_reefer():
    r = BM25Retriever(DOCS)
    cits = r.retrieve("reefer temperature logging", k=3)
    assert cits[0].source_id  # top hit exists
    assert any("reefer" in c.snippet.lower() or "temperature" in c.snippet.lower() for c in cits)


def test_rrf_fuse_combines_rankings():
    dense = [Citation(source_id="a", source_type="doc", snippet="a")]
    lex = [Citation(source_id="b", source_type="doc", snippet="b")]
    fused = rrf_fuse(dense, lex, k=2)
    ids = {c.source_id for c in fused}
    assert ids == {"a", "b"}


def test_hybrid_retriever():
    dense = DenseRetriever(StubLLM(), DOCS, "text-embedding-3-small")
    bm25 = BM25Retriever(DOCS)
    h = HybridRetriever(dense, bm25)
    cits = h.retrieve("cross-border customs Toronto Detroit", k=4)
    assert 1 <= len(cits) <= 4


def test_sql_retriever_template_path():
    r = SQLRetriever(StubLLM(), WAREHOUSE, "gpt-4o-mini", use_llm_sql=False)
    cits = r.retrieve("best on-time rate Toronto to Detroit", k=5)
    assert cits
    assert all(c.source_type == "sql" for c in cits)
    assert "on_time_rate" in cits[0].snippet


def test_guarded_sql_tool_blocks_ddl():
    tool = GuardedSQLTool(WAREHOUSE)
    res = tool.run(sql="DROP TABLE shipments")
    assert res["ok"] is False
    assert "rejected" in res["error"]


def test_guarded_sql_tool_runs_select():
    tool = GuardedSQLTool(WAREHOUSE)
    res = tool.run(sql="SELECT carrier FROM shipments")
    assert res["ok"] is True
    assert res["rows"]


def test_tool_registry():
    reg = ToolRegistry()
    tool = GuardedSQLTool(WAREHOUSE)
    reg.register(tool)
    assert "freight_sql" in reg.names()
    assert reg.get("freight_sql") is tool


@pytest.mark.parametrize("kind", ["inmemory", "sqlite"])
def test_memory_roundtrip(kind, tmp_path):
    if kind == "inmemory":
        store = InMemoryStore()
    else:
        store = SQLiteStore(db_path=str(tmp_path / "memory.sqlite"))
    store.append("s1", "user", "hello")
    store.append("s1", "assistant", "hi")
    hist = store.history("s1")
    assert [m["content"] for m in hist] == ["hello", "hi"]
    assert store.history("other") == []

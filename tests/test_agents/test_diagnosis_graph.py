"""G4-21.3: graph LangGraph của pipeline chẩn đoán (src/agents/graph.py).

Logic từng bước đã có test ở test_diagnose_contract.py / test_investigator.py; ở đây khoá cấu trúc graph và lối ra sớm.
"""

import pytest

from src.agents.diagnose import DiagnoseConfig, diagnose
from src.agents.graph import diagnosis_graph
from tests.fixtures.fake_datasource import FakeDataSource


def test_graph_nodes_and_edges():
    g = diagnosis_graph.get_graph()
    assert set(g.nodes) == {"__start__", "topology", "rank", "investigate", "verify", "finalize", "__end__"}
    edges = {(e.source, e.target) for e in g.edges}
    # Đường chính
    for edge in [("__start__", "topology"), ("topology", "rank"), ("rank", "investigate"),
                 ("investigate", "verify"), ("verify", "finalize"), ("finalize", "__end__")]:
        assert edge in edges
    # Lối ra sớm: datasource lỗi / không nghi phạm / timeout / agent lỗi
    for node in ("topology", "rank", "investigate"):
        assert (node, "__end__") in edges


@pytest.mark.asyncio
async def test_datasource_error_ends_before_investigate():
    class Broken(FakeDataSource):
        def topology(self, window):
            raise RuntimeError("prometheus down")

    called = []

    async def investigator(ctx):  # không được gọi
        called.append(ctx)
        raise AssertionError("investigate không được chạy khi topology lỗi")

    rca = await diagnose(Broken(), incident_id="inc-x", mode="replay", config=DiagnoseConfig(model="m"),
                         investigator=investigator)
    assert rca.confidence == "uncertain" and rca.uncertain_reason == "error"
    assert "prometheus down" in rca.summary
    assert called == []

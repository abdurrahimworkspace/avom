import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from avom_core import (
    HybridModelRouter,
    ModelMessage,
    ModelRequest,
    RoutingContext,
    SimulatedProvider,
    TaskComplexity,
)


class TestHybridModelRouter(unittest.TestCase):
    def setUp(self) -> None:
        self.local = SimulatedProvider(name="local-qwen", is_local=True, model="qwen2.5:1.5b")
        self.cloud = SimulatedProvider(name="cloud-frontier", is_local=False, model="frontier-pro")
        self.router = HybridModelRouter(self.local, self.cloud)
        self.req = ModelRequest(messages=[ModelMessage(role="user", content="Analyze logs")])

    def test_secret_taint_always_blocks_cloud_even_when_complex_and_preferred(self) -> None:
        ctx = RoutingContext(
            taints=frozenset({"secret"}),
            complexity=TaskComplexity.COMPLEX,
            online=True,
            cloud_enabled=True,
            preferred="cloud",
        )
        dec, resp = self.router.dispatch(ctx, self.req)
        self.assertEqual(dec.target, "local")
        self.assertTrue(dec.cloud_blocked)
        self.assertTrue(resp.is_local)
        self.assertEqual(len(self.cloud.calls), 0)
        self.assertEqual(len(self.local.calls), 1)

    def test_offline_falls_back_to_local(self) -> None:
        ctx = RoutingContext(
            taints=frozenset(),
            complexity=TaskComplexity.COMPLEX,
            online=False,
            cloud_enabled=True,
        )
        dec, resp = self.router.dispatch(ctx, self.req)
        self.assertEqual(dec.target, "local")
        self.assertFalse(dec.cloud_blocked)
        self.assertTrue(resp.is_local)

    def test_cloud_disabled_blocks_cloud(self) -> None:
        ctx = RoutingContext(
            taints=frozenset(),
            complexity=TaskComplexity.COMPLEX,
            online=True,
            cloud_enabled=False,
        )
        dec, _ = self.router.dispatch(ctx, self.req)
        self.assertEqual(dec.target, "local")
        self.assertTrue(dec.cloud_blocked)

    def test_light_task_routes_local_and_clean_complex_routes_cloud(self) -> None:
        dec_light, _ = self.router.dispatch(
            RoutingContext(complexity=TaskComplexity.LIGHT), self.req
        )
        self.assertEqual(dec_light.target, "local")

        dec_complex, resp_cloud = self.router.dispatch(
            RoutingContext(complexity=TaskComplexity.COMPLEX), self.req
        )
        self.assertEqual(dec_complex.target, "cloud")
        self.assertFalse(resp_cloud.is_local)
        self.assertEqual(len(self.cloud.calls), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

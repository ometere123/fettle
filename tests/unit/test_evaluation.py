from __future__ import annotations

import unittest
from decimal import Decimal

from fettle.core.contracts import ContractError
from fettle.evaluation import evaluate_exact_json, parse_json, plan_bounded_weights
from fettle.network import _max_weight_fraction, validate_local_endpoint


class EvaluationTests(unittest.TestCase):
    def test_local_network_reads_accept_only_loopback_websocket_endpoints(self) -> None:
        self.assertEqual(validate_local_endpoint("ws://127.0.0.1:9944"), "ws://127.0.0.1:9944")
        self.assertEqual(validate_local_endpoint("wss://[::1]:9944"), "wss://[::1]:9944")
        for endpoint in (
            "https://127.0.0.1:9944",
            "ws://example.com:9944",
            "ws://127.0.0.1:9944/path",
            "ws://user:pass@127.0.0.1:9944",
        ):
            with self.subTest(endpoint=endpoint), self.assertRaises(ContractError):
                validate_local_endpoint(endpoint)

    def test_chain_weight_limit_is_converted_conservatively(self) -> None:
        cap = _max_weight_fraction(32767)
        self.assertLessEqual(cap, Decimal(32767) / Decimal(65535))
        self.assertEqual(_max_weight_fraction(65535), Decimal("1.000000000000000000"))
        with self.assertRaises(ContractError):
            _max_weight_fraction(0)

    def test_exact_json_match_is_order_independent_and_numeric(self) -> None:
        expected = {"outer": [True, Decimal("1.0")], "value": "ok"}
        actual = {"value": "ok", "outer": [True, 1]}
        result = evaluate_exact_json(expected, actual)
        self.assertEqual(result["policy"], "exact-json-match-v1")
        self.assertEqual(result["score"], "1")
        self.assertTrue(result["matched"])
        self.assertEqual(result["expected_digest"], result["actual_digest"])

    def test_json_type_mismatch_scores_zero(self) -> None:
        result = evaluate_exact_json({"value": True}, {"value": 1})
        self.assertEqual(result["score"], "0")
        self.assertFalse(result["matched"])
        self.assertNotEqual(result["expected_digest"], result["actual_digest"])

    def test_parser_rejects_duplicate_keys_invalid_constants_and_oversize(self) -> None:
        for payload in ('{"x":1,"x":2}', '{"x":NaN}', " " * 65_537):
            with self.subTest(payload=payload[:20]), self.assertRaises(ContractError):
                parse_json(payload)

    def test_bounded_weights_saturate_and_redistribute_proportionally(self) -> None:
        plan = plan_bounded_weights({"2": "0.5", "0": "1", "1": "0.5", "3": "0"}, max_weight="0.4")
        rows = plan["weights"]
        self.assertEqual([row["uid"] for row in rows], [0, 1, 2, 3])
        self.assertEqual([row["weight"] for row in rows], [
            "0.400000000000000000",
            "0.300000000000000000",
            "0.300000000000000000",
            "0.000000000000000000",
        ])
        self.assertEqual(sum((Decimal(row["weight"]) for row in rows), Decimal(0)), Decimal(1))
        self.assertTrue(all(Decimal(row["weight"]) <= Decimal(plan["max_weight"]) for row in rows))
        self.assertEqual(plan["network_scope"], "not-selected")
        self.assertEqual(plan["dispatch"], "not-submitted")

    def test_weight_rounding_preserves_normalization_and_cap(self) -> None:
        plan = plan_bounded_weights({"0": "1", "1": "1", "2": "1"}, max_weight="0.333333333333333334")
        weights = [Decimal(row["weight"]) for row in plan["weights"]]
        self.assertEqual(sum(weights, Decimal(0)), Decimal(1))
        self.assertTrue(all(weight <= Decimal(plan["max_weight"]) for weight in weights))

    def test_weight_plans_reject_unusable_scores_and_caps(self) -> None:
        invalid = (
            ({"0": "0", "1": "0"}, "1"),
            ({"0": "1", "1": "0"}, "0.9"),
            ({"01": "1"}, "1"),
            ({"-1": "1"}, "1"),
            ({"65536": "1"}, "1"),
            ({"0": True}, "1"),
            ({"0": "1.1"}, "1"),
            ({"0": "1"}, "0"),
        )
        for scores, cap in invalid:
            with self.subTest(scores=scores, cap=cap), self.assertRaises(ContractError):
                plan_bounded_weights(scores, max_weight=cap)


if __name__ == "__main__":
    unittest.main()

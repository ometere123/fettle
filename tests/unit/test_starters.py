from __future__ import annotations

import unittest

from fettle.core.contracts import ContractError
from fettle.starters import evaluate_starter, list_starters, parse_trusted_callers


class StarterTests(unittest.TestCase):
    def test_catalog_has_three_deterministic_cpu_starters(self) -> None:
        items = list_starters()
        self.assertEqual([item["name"] for item in items], ["transform", "retrieve", "classify"])
        self.assertTrue(all(item["runtime"] == "CPU" and item["payment"] == "none" for item in items))

    def test_transform_starter(self) -> None:
        self.assertEqual(evaluate_starter("transform", {"text": "Fettle κ"}), {"text": "FETTLE Κ"})

    def test_retrieve_starter_is_stable_and_explains_lexical_scoring(self) -> None:
        result = evaluate_starter("retrieve", {
            "query": "subnet validator",
            "documents": [
                {"id": "b", "text": "validator subnet weights"},
                {"id": "a", "text": "subnet validator"},
                {"id": "c", "text": "wallet balance"},
            ],
        })
        self.assertEqual(result["scoring"], "query-token-overlap-v1")
        self.assertEqual([match["id"] for match in result["matches"]], ["a", "b"])
        self.assertEqual([match["score"] for match in result["matches"]], [2, 2])

    def test_classifier_returns_a_transparent_rule(self) -> None:
        self.assertEqual(
            evaluate_starter("classify", {"text": "Validator API is down"}),
            {"label": "incident", "matched_terms": ["down"], "policy": "fettle-rule-classifier-v1"},
        )
        self.assertEqual(evaluate_starter("classify", {"text": "wallet RPC details"})["label"], "technical")
        self.assertEqual(evaluate_starter("classify", {"text": "Good morning"})["label"], "general")

    def test_invalid_inputs_are_rejected(self) -> None:
        for name, payload in (
            ("missing", {}),
            ("transform", {"text": 123}),
            ("transform", {"text": "hello", "network": "mainnet"}),
            ("retrieve", {"query": "q", "documents": []}),
            ("retrieve", {"query": "q", "top_k": True, "documents": [{"id": "a", "text": "q"}]}),
            ("retrieve", {"query": "q", "documents": [{"id": "a", "text": "q"}, {"id": "a", "text": "q"}]}),
            ("retrieve", {"query": "q", "documents": [{"id": "a", "text": "q", "url": "http://127.0.0.1"}]}),
            ("classify", {"text": ""}),
        ):
            with self.subTest(name=name, payload=payload), self.assertRaises(ValueError):
                evaluate_starter(name, payload)

    def test_trusted_caller_parser_requires_explicit_scheme(self) -> None:
        def parse_scheme(value: str) -> int:
            if value != "sr25519":
                raise ValueError(value)
            return 1

        self.assertEqual(parse_trusted_callers(["hotkey-a=sr25519"], parse_scheme=parse_scheme), {"hotkey-a": 1})
        with self.assertRaisesRegex(ContractError, "HOTKEY=SCHEME"):
            parse_trusted_callers(["missing-scheme"], parse_scheme=lambda _: 1)


if __name__ == "__main__":
    unittest.main()

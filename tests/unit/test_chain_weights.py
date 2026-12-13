from __future__ import annotations

import unittest

from fettle.chain_weights import _approval_digest, _matches_plan, _wallet_label
from fettle.core.contracts import ContractError


class ChainWeightApprovalTests(unittest.TestCase):
    def test_approval_digest_is_canonical_and_covers_review(self) -> None:
        review = {"netuid": 2, "weights": [{"uid": 1, "weight": "1"}], "network_scope": "local"}
        digest = _approval_digest(review)
        self.assertEqual(digest, _approval_digest({"network_scope": "local", "weights": review["weights"], "netuid": 2}))
        self.assertRegex(digest, r"^sha256:[0-9a-f]{64}$")
        self.assertNotEqual(digest, _approval_digest({**review, "netuid": 3}))

    def test_wallet_and_hotkey_inputs_are_names_not_paths(self) -> None:
        self.assertEqual(_wallet_label("coldkey_1", "wallet name"), "coldkey_1")
        for invalid in ("../wallet", "/tmp/wallet", "two words", "", "x" * 65):
            with self.subTest(invalid=invalid), self.assertRaises(ContractError):
                _wallet_label(invalid, "wallet name")

    def test_readback_matches_only_the_signing_hotkey_weights(self) -> None:
        readback = {"signer_weights": {1: 1.0, 2: 0.0}}
        self.assertTrue(_matches_plan(readback, [1, 2], [1.0, 0.0]))
        self.assertFalse(_matches_plan(readback, [1], [1.0]))
        self.assertFalse(_matches_plan({"signer_weights": {1: 0.5}}, [1], [1.0]))


if __name__ == "__main__":
    unittest.main()

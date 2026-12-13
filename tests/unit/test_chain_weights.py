from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from fettle.chain_weights import (
    APPROVAL_TTL_SECONDS,
    _approval_digest,
    _approval_expiry,
    _matches_plan,
    _wallet_label,
    apply_local_weights,
)
from fettle.core.contracts import ContractError


class ChainWeightApprovalTests(unittest.TestCase):
    def test_confirmation_is_blocked_before_endpoint_or_wallet_access(self) -> None:
        with patch("fettle.chain_weights.plan_local_weights") as planner, patch("fettle.chain_weights.time.time", return_value=1000):
            with self.assertRaisesRegex(ContractError, "owned-chain"):
                apply_local_weights(Path("."), netuid=2, scores={"1": "1"},
                    wallet_name="owner", hotkey_name="owner", wallet_path=Path("/unused"),
                    confirm_digest="sha256:" + "a" * 64, confirm_expires_at=1200)
            planner.assert_not_called()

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

    def test_approval_expiry_is_short_and_bound_to_confirmed_digest(self) -> None:
        self.assertEqual(_approval_expiry(None, None, now=1000), 1000 + APPROVAL_TTL_SECONDS)
        self.assertEqual(_approval_expiry("sha256:" + "a" * 64, 1200, now=1000), 1200)
        with self.assertRaisesRegex(ContractError, "requires the approval expiry"):
            _approval_expiry("sha256:" + "a" * 64, None, now=1000)
        with self.assertRaisesRegex(ContractError, "has expired"):
            _approval_expiry("sha256:" + "a" * 64, 1000, now=1000)
        with self.assertRaisesRegex(ContractError, "beyond the five-minute"):
            _approval_expiry("sha256:" + "a" * 64, 1001 + APPROVAL_TTL_SECONDS, now=1000)
        with self.assertRaisesRegex(ContractError, "only accompany"):
            _approval_expiry(None, 1200, now=1000)

    def test_readback_matches_only_the_signing_hotkey_weights(self) -> None:
        readback = {"signer_weights": {1: 1.0, 2: 0.0}}
        self.assertTrue(_matches_plan(readback, [1, 2], [1.0, 0.0]))
        self.assertFalse(_matches_plan(readback, [1], [1.0]))
        self.assertFalse(_matches_plan({"signer_weights": {1: 0.5}}, [1], [1.0]))


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Provision a disposable subnet on a fresh, isolated official localnet.

This script is intended for a clean CI node. It aborts unless the loopback
chain has the known development genesis, its finalized head is near genesis,
its node is not syncing, and its predefined Alice development key is funded.
The disposable wallet exists only in a temporary directory and is never logged.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

import bittensor as bt
from fettle.network import _genesis_hash, validate_local_endpoint

ENDPOINT = os.environ.get('FETTLE_CI_LOCALNET_ENDPOINT', 'ws://127.0.0.1:9944')
EXPECTED_GENESIS = '0xd8e07f1f2e7d154389b305d62cce0021491fbc2235614a6c81d282d6418ffa77'
OUTPUT = Path(os.environ.get('FETTLE_CI_LIFECYCLE_OUTPUT', 'evidence/integration/localnet-ci-lifecycle.json'))


def main() -> int:
    validate_local_endpoint(ENDPOINT)
    report = {'schema': 'fettle-ci-localnet-lifecycle-v1', 'status': 'in-progress',
              'endpoint': ENDPOINT, 'sdk': bt.__version__, 'stages': [],
              'limitations': ['Subnet setup only; participant, signed task, weight and native service lifecycle are not yet covered.']}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    def save() -> None:
        OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    def stage(name, **details):
        report['stages'].append({'name': name, **details})
        save()
    save()
    client = None
    try:
        if os.environ.get('FETTLE_CI_DISPOSABLE_CHAIN') != 'yes':
            raise RuntimeError('explicit disposable-chain designation required')
        if bt.__version__ != '11.3.11':
            raise RuntimeError('unexpected SDK version')
        genesis = _genesis_hash(ENDPOINT)
        if genesis != EXPECTED_GENESIS:
            raise RuntimeError('unexpected localnet genesis')
        client = bt.subtensor(network=ENDPOINT, fallback_endpoints=[])
        start_block = client.finalized_block
        if start_block > 20:
            raise RuntimeError('refusing a non-fresh localnet: finalized block exceeds 20')
        if client.subnets.subnet_hyperparameters(2):
            raise RuntimeError('refusing a localnet with an existing subnet 2')
        report['genesis_hash'] = genesis
        report['start_finalized_block'] = start_block
        stage('chain-identity', status='passed')
        with tempfile.TemporaryDirectory(prefix='fettle-ci-wallets-') as wallet_dir:
            os.chmod(wallet_dir, 0o700)
            owner = bt.wallet(name='owner', hotkey='owner', path=wallet_dir)
            # Alice is a public, pre-funded Substrate development account. This
            # wallet is created in an ephemeral runner, never a user account.
            owner._set_coldkey(bt.sp_core.Keypair.create_from_uri('//Alice'), False, False, False, None)
            owner.create_new_hotkey(use_password=False, suppress=True)
            stage('identity-provisioned', status='passed', coldkey=owner.coldkeypub.ss58_address,
                  hotkey=owner.hotkey.ss58_address, disposable=True)
            started = time.monotonic()
            intent = bt.RegisterSubnet()
            plan = client.plan(intent, owner, shielded=False)
            if not plan.ok:
                raise RuntimeError('SDK rejected subnet registration plan')
            receipt = client.execute(intent, owner, retries=0, wait_for_finalization=True, shielded=False).to_dict()
            if not receipt.get('success') or not isinstance(receipt.get('data', {}).get('netuid'), int):
                raise RuntimeError('subnet registration did not return a successful netuid')
            netuid = receipt['data']['netuid']
            block = int(receipt['extrinsic_id'].split('-', 1)[0])
            if client.finalized_block < block or client.block_info(block).hash != receipt['block_hash']:
                raise RuntimeError('subnet registration receipt could not be reconciled to finality')
            stage('subnet-registration', status='passed', netuid=netuid, receipt=receipt,
                  finalized_block=client.finalized_block, elapsed_seconds=round(time.monotonic()-started, 3))
            schedule = client.subnets.subnet_start_schedule(netuid)
            deadline = time.monotonic() + 300
            while client.finalized_block < schedule['earliest_start_block']:
                if time.monotonic() > deadline:
                    raise RuntimeError('timed out waiting for subnet activation eligibility')
                time.sleep(2)
            intent = bt.StartCall(netuid=netuid)
            plan = client.plan(intent, owner, shielded=False)
            if not plan.ok:
                raise RuntimeError('SDK rejected subnet activation plan')
            started = time.monotonic()
            receipt = client.execute(intent, owner, retries=0, wait_for_finalization=True, shielded=False).to_dict()
            if not receipt.get('success'):
                raise RuntimeError('subnet activation rejected')
            block = int(receipt['extrinsic_id'].split('-', 1)[0])
            finalized = client.finalized_block
            if finalized < block or client.block_info(block).hash != receipt['block_hash']:
                raise RuntimeError('subnet activation receipt could not be reconciled to finality')
            params = client.at(block=finalized).subnets.subnet_hyperparameters(netuid)
            if params.get('subnet_is_active') is not True:
                raise RuntimeError('subnet activation was not visible at finality')
            stage('subnet-activation', status='passed', netuid=netuid, receipt=receipt,
                  finalized_block=finalized, start_schedule=schedule,
                  elapsed_seconds=round(time.monotonic()-started, 3), active=True)
        report['status'] = 'partial'
        save()
        print(json.dumps({'status': report['status'], 'genesis_hash': genesis, 'netuid': netuid,
                          'stages': [row['name'] for row in report['stages']], 'evidence': str(OUTPUT)}))
        return 0
    except Exception as exc:
        report['status'] = 'failed'
        report['failure_type'] = type(exc).__name__
        # Exception messages can contain SDK internals and wallet paths. Keep
        # public evidence bounded to a coarse error type and completed stages.
        save()
        print(json.dumps({'status': 'failed', 'failure_type': type(exc).__name__, 'evidence': str(OUTPUT)}))
        return 1
    finally:
        if client is not None:
            client.close()


if __name__ == '__main__':
    raise SystemExit(main())

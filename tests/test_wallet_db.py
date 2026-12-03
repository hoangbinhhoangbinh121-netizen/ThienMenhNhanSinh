"""Kiểm thử tích hợp ví với PostgreSQL thật. Chạy: TEST_DATABASE_URL=postgresql://... python -m unittest tests.test_wallet_db"""
import os
import unittest

try:
    import asyncpg  # noqa: F401
    HAVE = bool(os.environ.get("TEST_DATABASE_URL"))
except ImportError:  # pragma: no cover
    HAVE = False


@unittest.skipUnless(HAVE, "cần asyncpg + TEST_DATABASE_URL")
class WalletDBTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from database.db import Database
        from economy.wallet import WalletService
        self.db = Database(os.environ["TEST_DATABASE_URL"])
        await self.db.connect()
        await self.db.apply_schema()
        self.w = WalletService(self.db, starter=1000)
        self.uid = int.from_bytes(os.urandom(6), "big")
        await self.w.ensure_user(self.uid)

    async def asyncTearDown(self):
        await self.db.execute("DELETE FROM users WHERE user_id=$1", self.uid)
        await self.db.close()

    async def test_starter_once(self):
        await self.w.ensure_user(self.uid)
        self.assertEqual((await self.w.balance(self.uid))[0], 1000)

    async def test_reserve_commit_charges_once(self):
        tx = await self.w.reserve(self.uid, 400, idem_key="k1", reason="t")
        again = await self.w.reserve(self.uid, 400, idem_key="k1", reason="t")
        self.assertEqual(tx.tx_id, again.tx_id)
        self.assertEqual(await self.w.available(self.uid), 600)
        await self.w.commit(tx.tx_id)
        await self.w.commit(tx.tx_id)  # idempotent
        self.assertEqual(await self.w.balance(self.uid), (600, 0))

    async def test_rollback_restores(self):
        tx = await self.w.reserve(self.uid, 400, idem_key="k2", reason="t")
        await self.w.rollback(tx.tx_id)
        self.assertEqual(await self.w.balance(self.uid), (1000, 0))

    async def test_insufficient(self):
        from economy.wallet import InsufficientFunds
        with self.assertRaises(InsufficientFunds):
            await self.w.reserve(self.uid, 5000, idem_key="k3", reason="t")

    async def test_credit_idempotent(self):
        await self.w.credit(self.uid, 50, idem_key="r1", reason="t")
        await self.w.credit(self.uid, 50, idem_key="r1", reason="t")
        self.assertEqual((await self.w.balance(self.uid))[0], 1050)

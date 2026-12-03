"""WalletService – Economy Engine duy nhất của Ngoại Giới.

Thanh toán 2 pha:  reserve (giữ chỗ, trạng thái pending)  →  commit (trừ thật) | rollback (nhả).
Mọi giao dịch có idempotency_key UNIQUE ⇒ không bao giờ trừ/cộng hai lần cho cùng một sự kiện.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from database.db import Database


class WalletError(Exception):
    pass


class InsufficientFunds(WalletError):
    def __init__(self, need: int, available: int):
        super().__init__(f"Cần {need:,}, khả dụng {available:,}")
        self.need, self.available = need, available


@dataclass
class WalletTx:
    tx_id: int
    user_id: int
    kind: str
    amount: int
    status: str
    idempotency_key: str
    reason: str = ""
    created: bool = True  # False nếu là giao dịch đã tồn tại (idempotent replay)


def _tx(row) -> WalletTx:
    return WalletTx(row["tx_id"], row["user_id"], row["kind"], row["amount"], row["status"], row["idempotency_key"], row["reason"])


class WalletService:
    def __init__(self, db: Database, starter: int = 0):
        self.db, self.starter = db, starter

    # ---- tài khoản
    async def ensure_user(self, user_id: int, conn=None) -> bool:
        """Tạo user + ví + hồ sơ. Trả True nếu vừa tạo mới (và tặng Linh Thạch khởi đầu, đúng 1 lần)."""
        await self.db.execute("INSERT INTO users(user_id) VALUES($1) ON CONFLICT DO NOTHING", user_id, conn=conn)
        row = await self.db.fetchrow("INSERT INTO player_wallets(user_id) VALUES($1) ON CONFLICT DO NOTHING RETURNING user_id", user_id, conn=conn)
        await self.db.execute("INSERT INTO player_profiles(user_id) VALUES($1) ON CONFLICT DO NOTHING", user_id, conn=conn)
        if row is not None and self.starter > 0:
            await self.credit(user_id, self.starter, idem_key=f"starter:{user_id}", reason="Linh Thạch khởi đầu", conn=conn)
        return row is not None

    async def balance(self, user_id: int) -> tuple[int, int]:
        """(số dư, đang giữ chỗ)"""
        r = await self.db.fetchrow("SELECT balance, held FROM player_wallets WHERE user_id=$1", user_id)
        return (r["balance"], r["held"]) if r else (0, 0)

    async def available(self, user_id: int) -> int:
        b, h = await self.balance(user_id)
        return b - h

    # ---- chi tiêu 2 pha
    async def reserve(self, user_id: int, amount: int, *, idem_key: str, reason: str, ref_type: str | None = None,
                      ref_id: str | None = None, meta: dict[str, Any] | None = None) -> WalletTx:
        if amount <= 0:
            raise WalletError("Số tiền phải > 0")
        async with self.db.transaction() as conn:
            w = await conn.fetchrow("SELECT balance, held FROM player_wallets WHERE user_id=$1 FOR UPDATE", user_id)
            if w is None:
                raise WalletError("Chưa có ví")
            existing = await conn.fetchrow("SELECT * FROM wallet_transactions WHERE idempotency_key=$1", idem_key)
            if existing:
                tx = _tx(existing)
                tx.created = False
                if tx.status == "rolled_back":
                    raise WalletError("Giao dịch này đã bị hoàn tác; hãy tạo yêu cầu mới.")
                return tx
            avail = w["balance"] - w["held"]
            if avail < amount:
                raise InsufficientFunds(amount, avail)
            await conn.execute("UPDATE player_wallets SET held = held + $2, updated_at = now() WHERE user_id=$1", user_id, amount)
            row = await conn.fetchrow(
                """INSERT INTO wallet_transactions(user_id, kind, amount, status, idempotency_key, reason, ref_type, ref_id, meta)
                   VALUES($1,'spend',$2,'pending',$3,$4,$5,$6,$7) RETURNING *""",
                user_id, amount, idem_key, reason, ref_type, ref_id, meta or {})
            return _tx(row)

    async def commit(self, tx_id: int, conn=None) -> WalletTx:
        """Ghi nhận thanh toán. Truyền ``conn`` để commit CÙNG transaction với việc khởi tạo nhân sinh."""
        if conn is None:
            async with self.db.transaction() as c:
                return await self.commit(tx_id, conn=c)
        row = await conn.fetchrow("SELECT * FROM wallet_transactions WHERE tx_id=$1 FOR UPDATE", tx_id)
        if row is None:
            raise WalletError("Không có giao dịch")
        if row["status"] == "committed":
            return _tx(row)  # idempotent – không trừ lần 2
        if row["status"] != "pending":
            raise WalletError(f"Giao dịch ở trạng thái {row['status']}")
        w = await conn.fetchrow(
            """UPDATE player_wallets SET balance = balance - $2, held = held - $2, total_spent = total_spent + $2, updated_at = now()
               WHERE user_id=$1 RETURNING balance""", row["user_id"], row["amount"])
        upd = await conn.fetchrow(
            "UPDATE wallet_transactions SET status='committed', balance_after=$2, settled_at=now() WHERE tx_id=$1 RETURNING *",
            tx_id, w["balance"])
        return _tx(upd)

    async def rollback(self, tx_id: int, conn=None) -> WalletTx | None:
        if conn is None:
            async with self.db.transaction() as c:
                return await self.rollback(tx_id, conn=c)
        row = await conn.fetchrow("SELECT * FROM wallet_transactions WHERE tx_id=$1 FOR UPDATE", tx_id)
        if row is None or row["status"] != "pending":
            return _tx(row) if row else None  # đã commit/rollback: không đụng tới
        await conn.execute("UPDATE player_wallets SET held = held - $2, updated_at = now() WHERE user_id=$1", row["user_id"], row["amount"])
        upd = await conn.fetchrow("UPDATE wallet_transactions SET status='rolled_back', settled_at=now() WHERE tx_id=$1 RETURNING *", tx_id)
        return _tx(upd)

    async def release_stale_pending(self, max_age_seconds: int = 900) -> int:
        """Khởi động lại bot: nhả các giữ chỗ mồ côi (không có nhân sinh nào gắn với chúng)."""
        rows = await self.db.fetch(
            """SELECT t.tx_id FROM wallet_transactions t
               WHERE t.status='pending' AND t.created_at < now() - make_interval(secs => $1)""", float(max_age_seconds))
        for r in rows:
            await self.rollback(r["tx_id"])
        return len(rows)

    # ---- thu nhập / điều chỉnh (committed ngay, idempotent)
    async def credit(self, user_id: int, amount: int, *, idem_key: str, reason: str, kind: str = "earn",
                     ref_type: str | None = None, ref_id: str | None = None, meta: dict[str, Any] | None = None,
                     conn=None) -> WalletTx:
        if amount <= 0:
            raise WalletError("Số tiền phải > 0")
        if conn is None:
            async with self.db.transaction() as c:
                return await self.credit(user_id, amount, idem_key=idem_key, reason=reason, kind=kind, ref_type=ref_type,
                                         ref_id=ref_id, meta=meta, conn=c)
        existing = await conn.fetchrow("SELECT * FROM wallet_transactions WHERE idempotency_key=$1", idem_key)
        if existing:
            tx = _tx(existing)
            tx.created = False
            return tx
        w = await conn.fetchrow(
            "UPDATE player_wallets SET balance = balance + $2, total_earned = total_earned + $2, updated_at = now() WHERE user_id=$1 RETURNING balance",
            user_id, amount)
        if w is None:
            raise WalletError("Chưa có ví")
        row = await conn.fetchrow(
            """INSERT INTO wallet_transactions(user_id, kind, amount, status, idempotency_key, reason, ref_type, ref_id, balance_after, meta, settled_at)
               VALUES($1,$2,$3,'committed',$4,$5,$6,$7,$8,$9,now()) RETURNING *""",
            user_id, kind, amount, idem_key, reason, ref_type, ref_id, w["balance"], meta or {})
        return _tx(row)

    async def admin_adjust(self, user_id: int, delta: int, *, idem_key: str, reason: str) -> WalletTx:
        if delta > 0:
            return await self.credit(user_id, delta, idem_key=idem_key, reason=reason, kind="admin_grant")
        amount = -delta
        async with self.db.transaction() as conn:
            w = await conn.fetchrow("SELECT balance, held FROM player_wallets WHERE user_id=$1 FOR UPDATE", user_id)
            if w is None:
                raise WalletError("Chưa có ví")
            if w["balance"] - w["held"] < amount:
                raise InsufficientFunds(amount, w["balance"] - w["held"])
            existing = await conn.fetchrow("SELECT * FROM wallet_transactions WHERE idempotency_key=$1", idem_key)
            if existing:
                return _tx(existing)
            nb = await conn.fetchval("UPDATE player_wallets SET balance = balance - $2, updated_at = now() WHERE user_id=$1 RETURNING balance", user_id, amount)
            row = await conn.fetchrow(
                """INSERT INTO wallet_transactions(user_id, kind, amount, status, idempotency_key, reason, balance_after, settled_at)
                   VALUES($1,'admin_revoke',$2,'committed',$3,$4,$5,now()) RETURNING *""", user_id, amount, idem_key, reason, nb)
            return _tx(row)

    # ---- thống kê
    async def history(self, user_id: int, limit: int = 15):
        return await self.db.fetch(
            "SELECT * FROM wallet_transactions WHERE user_id=$1 AND status <> 'rolled_back' ORDER BY tx_id DESC LIMIT $2", user_id, limit)

    async def stats(self, user_id: int) -> dict[str, int]:
        r = await self.db.fetchrow("SELECT balance, held, total_earned, total_spent FROM player_wallets WHERE user_id=$1", user_id)
        return dict(r) if r else {"balance": 0, "held": 0, "total_earned": 0, "total_spent": 0}

    async def earned_since(self, user_id: int, hours: int, kind: str = "earn", ref_type: str | None = None) -> int:
        return await self.db.fetchval(
            """SELECT COALESCE(SUM(amount),0) FROM wallet_transactions
               WHERE user_id=$1 AND kind=$2 AND status='committed' AND created_at > now() - make_interval(hours => $3)
                 AND ($4::text IS NULL OR ref_type=$4)""", user_id, kind, hours, ref_type)

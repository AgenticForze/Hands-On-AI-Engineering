"""Tracks pending human-approval requests for signals that passed risk checks."""

from __future__ import annotations

from typing import Optional

from models import ApprovalRequest, ApprovalStatus, TradeSignal
from storage import Storage


class ApprovalManager:
    def __init__(self, storage: Storage, timeout_seconds: int = 300):
        self.storage = storage
        self.timeout_seconds = timeout_seconds
        self._pending: dict[str, ApprovalRequest] = {}

    def create(self, signal: TradeSignal) -> ApprovalRequest:
        request = ApprovalRequest(signal=signal, timeout_seconds=self.timeout_seconds)
        self._pending[request.approval_id] = request
        self.storage.save_approval(request)
        return request

    def resolve(self, approval_id: str, approved: bool) -> Optional[ApprovalRequest]:
        request = self._pending.get(approval_id)
        if request is None:
            return None
        if request.status != ApprovalStatus.PENDING:
            return request

        if request.is_expired():
            request.status = ApprovalStatus.EXPIRED
        else:
            request.status = ApprovalStatus.APPROVED if approved else ApprovalStatus.REJECTED

        self.storage.save_approval(request)
        del self._pending[approval_id]
        return request

    def expire_stale(self) -> list[ApprovalRequest]:
        expired = []
        for approval_id, request in list(self._pending.items()):
            if request.is_expired():
                request.status = ApprovalStatus.EXPIRED
                self.storage.save_approval(request)
                expired.append(request)
                del self._pending[approval_id]
        return expired

    def get(self, approval_id: str) -> Optional[ApprovalRequest]:
        return self._pending.get(approval_id)

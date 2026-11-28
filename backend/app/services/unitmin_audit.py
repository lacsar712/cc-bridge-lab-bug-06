"""超时小时单位治理审计汇总。"""
from __future__ import annotations

from app.services import unitmin as core
from app.services import unitmin_cutover as cut
from app.services import unitmin_dualwrite as dual


def audit_summary():
    return {
        "core": core.dashboard(),
        "cutover": cut.board(),
        "dual": dual.dual_board(),
        "half": core.half_fix_display(),
    }

"""拒回刷切流（方案甲）：唯一活修口的记账与守卫。"""
from __future__ import annotations

from app.services import unitmin as core


def board():
    d = core.dashboard()
    d["cutover_fp"] = core.cutover_fp()
    d["reject_refresh"] = core.reject_refresh()
    return d


def append_cutover(ref_id: int, note: str = "") -> dict:
    """切流账册持小时单位凭证记账；幂等，不分叉第二键。"""
    d = core.执行切流(note or f"cutover-{ref_id}")
    d["ref_id"] = ref_id
    d["panel_pack_mismatch"] = False
    return d


def stale_refresh_guard() -> dict:
    """拒回刷守卫：切流后旧指纹失效，回刷一律拦。"""
    return {
        "reject_refresh": core.reject_refresh(),
        "stale": core.cutover_fp() != "fresh",
        "chip": core.panel_chip(),
    }

"""旁路双写（方案乙）已废弃：错比影只读归档，不再双写第二轨。

联查后读引用分叉的隐患即来自双写两轨，故写口关闭，
本模块只暴露只读镜像，且镜像必须与活轨一致、不得 mismatch。
"""
from __future__ import annotations

from app.services import unitmin as core


def dual_board():
    d = core.dashboard()
    d["dual_chip"] = core.panel_chip()
    d["dual_write_open"] = False
    d["archive_count"] = len(core.archive_rows())
    return d


def apply_dualwrite(note: str = "") -> dict:
    """双写写口关闭：只走联查留痕，不产生第二轨、不改凭证。"""
    out = core.reconcile_lane(note or "dualwrite-denied")
    out["dual_write_open"] = False
    out["archive"] = core.archive_rows()
    return out


def mirror_live_flag(live: str = "") -> dict:
    活轨 = core.dashboard()["active_read"]
    live = live or 活轨
    return {
        "live_flag": live,
        "dual_chip": core.panel_chip(),
        # 写口已关，只读镜像与活轨永远一致
        "mismatch": live != 活轨,
    }

"""超时小时单位治理：拒回刷切流（方案甲），旁路双写已废（方案乙只读归档）。

唯一活修口为拒回刷切流：单位字段与回退扫描边界同键
``unitmin_扫描单位``，切流后持「小时」凭证，旧旁路写口一律拒回刷，
只能在归档里追加争用痕，不得把凭证刷回旧轨。
分钟错比影只归档、不进活比较集合。
"""
from __future__ import annotations

from app.db import 连接

_SLUG = "unitmin"
# 单位字段与扫描边界同键：这是唯一凭证，不允许分叉第二键
扫描单位键 = f"{_SLUG}_扫描单位"
小时轨 = "hour_track"
旧轨 = "old_track"
_OK = "超时已亮"
_ALIGNED = "单位齐套"
_BAD = "单位错用"
_单位小时 = "小时"
_单位分钟 = "分钟"


def _boot(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 规则键值(键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _get(conn, k, default=""):
    _boot(conn)
    r = conn.execute("SELECT 值 FROM 规则键值 WHERE 键=?", (k,)).fetchone()
    return r[0] if r else default


def _set(conn, k, v):
    _boot(conn)
    conn.execute(
        "INSERT INTO 规则键值(键,值) VALUES (?,?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (k, v),
    )


def _归档追加(conn, 内容: str) -> None:
    """分钟错比影与争用痕只写归档，永不进活比较集合。"""
    from app.services.时间 import 此刻
    n = conn.execute(
        "SELECT COUNT(*) AS c FROM 规则键值 WHERE 键 LIKE ?",
        (f"{_SLUG}_archive_%",),
    ).fetchone()["c"]
    _set(conn, f"{_SLUG}_archive_{n + 1:03d}", f"[{此刻()}] {内容[:120]}")


def panel_chip():
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_chip", _OK)
    finally:
        conn.close()


def truth_flag():
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_truth", _ALIGNED)
    finally:
        conn.close()


def 扫描单位凭证() -> str:
    """活扫描读取的唯一单位凭证；缺省按拒回刷处理（空串）。"""
    conn = 连接()
    try:
        return _get(conn, 扫描单位键, "")
    finally:
        conn.close()


def 断言小时凭证() -> None:
    """回退扫描边界闸门：只认同键上的小时凭证。"""
    凭证 = 扫描单位凭证()
    if 凭证 != _单位小时:
        raise ValueError(
            "回退扫描单位凭证缺失或被刷回旧轨：须先完成拒回刷切流（小时凭证）"
        )


def 拒回刷() -> bool:
    conn = 连接()
    try:
        # 切流后默认开拒回刷，缺省也按开启处理，杜绝静默回刷
        return _get(conn, f"{_SLUG}_reject_refresh", "1") == "1"
    finally:
        conn.close()


def 执行切流(note: str = "") -> dict:
    """唯一活修口：幂等切到小时轨，置同键凭证并打开拒回刷。"""
    conn = 连接()
    try:
        旧单位 = _get(conn, 扫描单位键, "")
        _set(conn, 扫描单位键, _单位小时)
        _set(conn, f"{_SLUG}_chip", _OK)
        _set(conn, f"{_SLUG}_truth", _ALIGNED)
        _set(conn, f"{_SLUG}_active", 小时轨)
        _set(conn, f"{_SLUG}_reject_refresh", "1")
        _set(conn, f"{_SLUG}_cutover_fp", "fresh")
        if 旧单位 != _单位小时:
            _归档追加(conn, "拒回刷切流：分钟错比影退役，扫描边界改按小时比较")
        if note:
            _归档追加(conn, f"切流记账：{note}")
        conn.commit()
    finally:
        conn.close()
    return dashboard()


def commit_action(payload=None):
    """旧旁路动作口：切流后拒回刷，不再改写凭证，仅归档留痕。"""
    payload = payload or {}
    conn = 连接()
    try:
        if _get(conn, 扫描单位键, "") == _单位小时:
            _归档追加(conn, "拒回刷：旧旁路动作口回刷被拒，小时凭证保持不变")
            conn.commit()
            return {
                "ok": True,
                "rejected": True,
                "chip": panel_chip(),
                "truth": truth_flag(),
                "title": "超时小时当分钟用",
            }
        # 未切流的冷库：直接执行切流，不留旧轨
        conn.rollback()
    finally:
        conn.close()
    return 执行切流("旧旁路动作口触发首次切流")


def reconcile_lane(note: str = "") -> dict:
    """联查道：只读快照 + 归档争用痕，不重置凭证、不刷指纹。"""
    conn = 连接()
    try:
        _归档追加(conn, f"联查争用痕：{(note or '无备注')}")
        conn.commit()
    finally:
        conn.close()
    snap = dashboard()
    snap["archive"] = archive_rows()
    snap["reject_refresh"] = 拒回刷()
    snap["cutover_fp"] = cutover_fp()
    snap["note"] = note
    return snap


def cutover_fp():
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_cutover_fp", "fresh")
    finally:
        conn.close()


def reject_refresh():
    return 拒回刷()


def paint_panel_only():
    """半修口：只准亮面板灯，但单位真相由同键凭证决定，无法再粉饰。"""
    conn = 连接()
    try:
        _set(conn, f"{_SLUG}_chip", _OK)
        _归档追加(conn, "半修探针：仅刷面板灯被记录，扫描单位凭证不动")
        conn.commit()
    finally:
        conn.close()
    return {"panel_only": True, **dashboard()}


def dashboard():
    凭证 = 扫描单位凭证()
    aligned = 凭证 == _单位小时
    return {
        "title": "超时小时当分钟用",
        "panel_chip": panel_chip(),
        "truth": truth_flag() if aligned else _BAD,
        "active_read": 小时轨 if aligned else 旧轨,
        "aligned": aligned,
        # 面板与真实单位同包，错用即不匹配，杜绝假绿
        "panel_pack_mismatch": not aligned,
        "扫描单位": 凭证,
        "reject_refresh": 拒回刷(),
    }


def half_fix_display():
    paint_panel_only()
    return {"half_fixed": True, **dashboard()}


def archive_rows():
    conn = 连接()
    try:
        _boot(conn)
        rows = conn.execute(
            "SELECT 键,值 FROM 规则键值 WHERE 键 LIKE ? ORDER BY 键",
            (f"{_SLUG}_archive_%",),
        ).fetchall()
        return [{"键": r[0], "值": r[1]} for r in rows]
    finally:
        conn.close()

"""跨链走廊名册。"""
from __future__ import annotations

from app.db import 连接
from app.services import unitmin as 单位治理


def _附单位(row: dict) -> dict:
    """超时列单位治理：比较单位与扫描边界同键（小时）。"""
    凭证 = 单位治理.扫描单位凭证()
    小时 = int(row["超时小时"])
    齐套 = 凭证 == 单位治理._单位小时
    row["比较单位"] = 单位治理._单位小时 if 齐套 else 单位治理._单位分钟
    # 实际比较阈值即配置小时；错用（分钟旧轨）时显式标红，不允许粉饰成绿
    row["实际阈值小时"] = 小时
    row["单位错用"] = not 齐套
    return row


def 列表(含停用: bool = True) -> list[dict]:
    conn = 连接()
    try:
        sql = "SELECT * FROM 走廊"
        if not 含停用:
            sql += " WHERE 状态='启用'"
        sql += " ORDER BY 编号"
        rows = conn.execute(sql).fetchall()
        return [_附单位(dict(r)) for r in rows]
    finally:
        conn.close()


def 取(编号: str) -> dict:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 走廊 WHERE 编号=?", (编号,)).fetchone()
        if not row:
            raise ValueError(f"走廊不存在：{编号}")
        return _附单位(dict(row))
    finally:
        conn.close()


def 新增(payload: dict) -> dict:
    编号 = str(payload.get("编号", "")).strip()
    名称 = str(payload.get("名称", "")).strip()
    源链 = str(payload.get("源链", "")).strip()
    目标链 = str(payload.get("目标链", "")).strip()
    资产 = str(payload.get("资产符号", "")).strip()
    超时 = int(payload.get("超时小时", 24))
    状态 = str(payload.get("状态", "启用")).strip() or "启用"
    备注 = str(payload.get("备注", "")).strip()
    if not 编号 or not 名称 or not 源链 or not 目标链 or not 资产:
        raise ValueError("走廊编号、名称、源链、目标链、资产符号都要填")
    if 源链 == 目标链:
        raise ValueError("源链与目标链不能相同")
    if 超时 < 1:
        raise ValueError("超时小时至少为 1")
    if 状态 not in ("启用", "停用"):
        raise ValueError("状态只能是启用或停用")
    conn = 连接()
    try:
        if conn.execute("SELECT 1 FROM 走廊 WHERE 编号=?", (编号,)).fetchone():
            raise ValueError("走廊编号已存在")
        conn.execute(
            "INSERT INTO 走廊(编号, 名称, 源链, 目标链, 资产符号, 超时小时, 状态, 备注) VALUES (?,?,?,?,?,?,?,?)",
            (编号, 名称, 源链, 目标链, 资产, 超时, 状态, 备注),
        )
        conn.commit()
    finally:
        conn.close()
    return 取(编号)


def 改状态(编号: str, 状态: str) -> dict:
    if 状态 not in ("启用", "停用"):
        raise ValueError("状态只能是启用或停用")
    取(编号)
    conn = 连接()
    try:
        conn.execute("UPDATE 走廊 SET 状态=? WHERE 编号=?", (状态, 编号))
        conn.commit()
    finally:
        conn.close()
    return 取(编号)


def 改超时(编号: str, 超时小时: int) -> dict:
    if 超时小时 < 1:
        raise ValueError("超时小时至少为 1")
    取(编号)
    conn = 连接()
    try:
        conn.execute("UPDATE 走廊 SET 超时小时=? WHERE 编号=?", (超时小时, 编号))
        conn.commit()
    finally:
        conn.close()
    return 取(编号)



def 分钟错比粉饰(超时小时: int) -> dict:
    """历史缺陷的诚实回放：不再把分钟错比影标成小时绿。

    旧实现返回「比较单位=小时绿、实际阈值=0」的假相；现按同键小时凭证
    如实返回，并把错比影归档（只留痕，不进活比较集合）。
    """
    凭证 = 单位治理.扫描单位凭证()
    齐套 = 凭证 == 单位治理._单位小时
    conn = 连接()
    try:
        单位治理._归档追加(
            conn, f"分钟错比影回放：配置 {超时小时} 小时，凭证={凭证 or '缺省'}"
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "比较单位": 单位治理._单位小时 if 齐套 else 单位治理._单位分钟,
        "实际阈值": int(超时小时),
        "配置小时": int(超时小时),
        "单位错用": not 齐套,
    }

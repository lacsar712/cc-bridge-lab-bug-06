"""bridge-bug-06 红测甲：未到期锁定被提前入匣（回退扫描把超时小时当分钟）。

夹具键刚装载就扫描：刚装载（装载于=此刻）的待证锁定，走廊超时 24 小时，
绝不能被扫入回退匣。当前缺陷把正小时静默改写成 0，已超时(...,0) 恒真，
未到期锁定被提前入匣而页灯仍绿——这支必须先红。
"""
import pytest

from app.db import 连接
from app.services.时间 import 此刻, 解析


async def _登录(client):
    res = await client.post("/api/login", json={"账号": "admin", "密码": "123456"})
    assert res.status == 200


def _走廊锁状态(走廊编号: str) -> dict[str, str]:
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT 编号, 状态 FROM 锁定收据 WHERE 走廊编号=?", (走廊编号,)
        ).fetchall()
        return {r["编号"]: r["状态"] for r in rows}
    finally:
        conn.close()


def _回退匣锁定编号() -> set[str]:
    conn = 连接()
    try:
        return {r["锁定编号"] for r in conn.execute("SELECT 锁定编号 FROM 回退匣").fetchall()}
    finally:
        conn.close()


@pytest.mark.asyncio
async def test_刚装载的未到期锁定不得提前入匣(app_client):
    client = await app_client()
    try:
        await _登录(client)
        # 专用走廊：超时 24 小时
        r = await client.post("/api/corridors", json={
            "编号": "CR-UNIT-A", "名称": "单位甲走廊", "源链": "ChainA", "目标链": "ChainB",
            "资产符号": "USDC", "超时小时": 24,
        })
        assert r.status == 200, await r.text()

        # 夹具键刚装载就扫描
        r = await client.post("/api/locks/fixture", json={
            "走廊编号": "CR-UNIT-A", "夹具名": "锁定样例_正常.json",
        })
        assert r.status == 200, await r.text()
        装载 = await r.json()
        assert 装载["成功"] == 3
        新锁 = set(装载["新建"])

        r = await client.post("/api/refunds/scan", json={})
        assert r.status == 200, await r.text()
        扫描 = await r.json()

        # 扫描必须持小时单位凭证，且边界与单位同键
        assert 扫描.get("扫描单位") == "小时"

        # 刚装载、远未到 24h 的锁定一条都不许进回退匣，状态仍为待证
        assert _回退匣锁定编号().isdisjoint(新锁), "未到期锁定被提前入匣"
        状态 = _走廊锁状态("CR-UNIT-A")
        assert all(s == "待证" for s in 状态.values()), 状态

        # 对照：真正超过 24 小时的锁定仍要能被扫入，证明扫描没被整个废掉
        conn = 连接()
        try:
            旧 = next(iter(新锁))
            旧时 = (解析(此刻())).replace(microsecond=0)
            from datetime import timedelta
            conn.execute(
                "UPDATE 锁定收据 SET 装载于=? WHERE 编号=?",
                ((旧时 - timedelta(hours=25)).strftime("%Y-%m-%d %H:%M:%S"), 旧),
            )
            conn.commit()
        finally:
            conn.close()

        r = await client.post("/api/refunds/scan", json={})
        assert r.status == 200, await r.text()
        assert 旧 in _回退匣锁定编号(), "真超时锁定反而未入匣，扫描被错误关停"
        # 其余两条未到期的仍不动
        assert _回退匣锁定编号().isdisjoint(新锁 - {旧})
    finally:
        await client.close()

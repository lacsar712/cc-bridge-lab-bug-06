"""bridge-bug-06 红测丙（争用）：双扫描互盖单位错比。

并发双请求同时扫回退匣，单位凭证（扫描边界同键）不得被互盖回旧轨；
拒回刷必须真的拦住旧旁路写口；争用痕留在说明与归档。
"""
import asyncio

import pytest

from app.db import 连接
from app.services import 说明 as 说明服
from app.services import unitmin as core
from app.services import unitmin_cutover as cut
from app.services import unitmin_dualwrite as dual


async def _登录(client):
    res = await client.post("/api/login", json={"账号": "admin", "密码": "123456"})
    assert res.status == 200


def _凭证() -> str:
    conn = 连接()
    try:
        row = conn.execute(
            "SELECT 值 FROM 规则键值 WHERE 键=?", (f"{core._SLUG}_扫描单位",)
        ).fetchone()
        return row[0] if row else ""
    finally:
        conn.close()


@pytest.mark.asyncio
async def test_并发双扫描不互盖单位凭证(app_client):
    client = await app_client()
    try:
        await _登录(client)
        await client.post("/api/corridors", json={
            "编号": "CR-UNIT-C", "名称": "单位丙走廊", "源链": "ChainP", "目标链": "ChainQ",
            "资产符号": "USDC", "超时小时": 24,
        })
        await client.post("/api/locks/fixture", json={
            "走廊编号": "CR-UNIT-C", "夹具名": "锁定样例_正常.json",
        })

        # 双会话并发扫描，互盖会把凭证刷回 old_track 或留分钟错比
        r1, r2 = await asyncio.gather(
            client.post("/api/refunds/scan", json={}),
            client.post("/api/refunds/scan", json={}),
        )
        assert r1.status == 200 and r2.status == 200
        j1, j2 = await r1.json(), await r2.json()
        assert j1["扫描单位"] == "小时" and j2["扫描单位"] == "小时"
        assert _凭证() == "小时", "并发双扫描互盖了单位凭证"

        # 再来一轮：旧旁路写口尝试回刷，必须被拒
        core.commit_action()
        core.reconcile_lane("争用探针")
        assert _凭证() == "小时", "旁路回刷把扫描边界刷回旧轨"
        assert core.reject_refresh() is True
        守卫 = cut.stale_refresh_guard()
        assert 守卫["reject_refresh"] is True and 守卫["stale"] is False

        # 切流记账幂等且留下争用痕，不产生第二条单位键
        切 = cut.append_cutover(1, "拒回刷切流")
        assert 切["active_read"] == "hour_track"
        assert 切["reject_refresh"] is True
        assert _凭证() == "小时"
        conn = 连接()
        try:
            n = conn.execute(
                "SELECT COUNT(*) AS c FROM 规则键值 WHERE 键=?",
                (f"{core._SLUG}_扫描单位",),
            ).fetchone()["c"]
        finally:
            conn.close()
        assert n == 1, "单位字段与扫描边界必须同键，不得分叉第二键"

        # 旁路双写口关闭，镜像只反映活轨
        镜 = dual.mirror_live_flag("hour_track")
        assert 镜["mismatch"] is False and 镜["live_flag"] == "hour_track"

        # 争用痕留在说明（主链说明的预留切口处）
        切口 = 说明服.主链说明()["预留切口"]
        assert any("unitmin" in x and ("争用" in x or "拒回刷" in x) for x in 切口)
        # 归档里也留痕
        assert any("争用" in r["值"] or "拒回刷" in r["值"] for r in core.archive_rows())
    finally:
        await client.close()

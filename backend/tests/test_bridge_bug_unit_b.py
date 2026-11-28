"""bridge-bug-06 红测乙：走廊把分钟错比影误标成小时绿。

走廊超时列必须按小时诚实给出比较单位；只改提示单位、不改比较（半修）
仍算失败。错比影要归档可见，但归档影子不得被活扫描读取。
"""
import pytest

from app.services import 走廊 as 走廊服
from app.services import unitmin as core
from app.services import unitmin_dualwrite as dual


async def _登录(client):
    res = await client.post("/api/login", json={"账号": "admin", "密码": "123456"})
    assert res.status == 200


@pytest.mark.asyncio
async def test_走廊超时列诚实标注小时且不粉饰(app_client):
    client = await app_client()
    try:
        await _登录(client)
        r = await client.post("/api/corridors", json={
            "编号": "CR-UNIT-B", "名称": "单位乙走廊", "源链": "ChainX", "目标链": "ChainY",
            "资产符号": "USDT", "超时小时": 18,
        })
        assert r.status == 200, await r.text()

        # 列表接口要带得出比较单位，且单位是小时而非分钟
        列表 = await (await client.get("/api/corridors")).json()
        行 = next(x for x in 列表["列表"] if x["编号"] == "CR-UNIT-B")
        assert 行["比较单位"] == "小时"
        assert 行["实际阈值小时"] == 18
        assert 行["单位错用"] is False

        # 详情卡：服务层同样诚实
        详情 = 走廊服.取("CR-UNIT-B")
        assert 详情["比较单位"] == "小时"
        assert 详情["实际阈值小时"] == 18

        # 粉饰函数不得再返回「小时绿 / 阈值 0」这一套假相
        影 = 走廊服.分钟错比粉饰(18)
        assert 影["比较单位"] == "小时"
        assert 影["实际阈值"] == 18, "分钟错比影仍被误标成小时绿"

        # 错比影归档：看得到历史错用，但归档影子不进活比较集合
        归档 = core.archive_rows()
        assert any("分钟" in r["值"] for r in 归档), "分钟错比影未归档"
        看板 = core.dashboard()
        assert 看板["truth"] == "单位齐套"
        assert 看板["active_read"] == "hour_track"
        assert 看板["aligned"] is True
        # 半修（只刷面板灯）必须被拒，不允许出现 panel 绿而 truth 错用
        半修 = core.paint_panel_only()
        assert 半修["panel_pack_mismatch"] is False
        assert 半修["truth"] == "单位齐套"

        # 旁路双写口不得再写第二轨：只返回只读影子，不能改凭证
        双写 = dual.apply_dualwrite("探针")
        assert 双写["dual_write_open"] is False
        assert core.dashboard()["active_read"] == "hour_track"
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_夹具四界单位齐套(app_client):
    client = await app_client()
    try:
        await _登录(client)
        夹具 = await (await client.get("/api/fixtures")).json()
        for f in 夹具["列表"]:
            assert f["时间单位"] == "小时", f
    finally:
        await client.close()

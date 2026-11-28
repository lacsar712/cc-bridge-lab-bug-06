"""bridge-bug-06 修后巡视：双会话 + 五页 + 并发双扫描 + 对账不假绿。

独立可执行：.venv/bin/python verify_双扫.py
"""
from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIX = ROOT.parent / "fixtures"

async def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="bb06_verify_"))
    os.environ["数据目录"] = str(tmp / "data")
    os.environ["夹具目录"] = str(FIX)
    import app.db as db
    db.数据目录 = tmp / "data"
    db.夹具目录 = FIX
    db.库路径 = db.数据目录 / "桥索.db"

    from aiohttp.test_utils import TestClient, TestServer
    from app.main import 创建应用
    from app.services import unitmin as core

    app = 创建应用()
    # 第二账号：登录会清掉同账号旧会话，双会话须用两个账号才真正独立
    from app.db import 连接
    conn = 连接()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO 用户(账号, 密码, 显示名) VALUES (?,?,?)",
            ("admin2", "123456", "巡视副班"),
        )
        conn.commit()
    finally:
        conn.close()
    server = TestServer(app)
    会话甲 = TestClient(server)
    会话乙 = TestClient(server)
    await 会话甲.start_server()
    await 会话乙.start_server()
    try:
        async def login(c, 账号):
            r = await c.post("/api/login", json={"账号": 账号, "密码": "123456"})
            assert r.status == 200, await r.text()

        await login(会话甲, "admin")
        await login(会话乙, "admin2")

        # 1) 巡视五页
        五页 = ["/", "/p/走廊名册.html", "/p/锁定装载.html", "/p/证明核验.html",
                "/p/铸入账.html", "/p/回退匣.html", "/p/双边贯验.html", "/p/桥规.html"]
        for path in 五页:
            r = await 会话甲.get(path)
            assert r.status == 200, (path, r.status)
            print(f"[页面] {path} 200")
        js = await (await 会话甲.get("/static/js/pages/refunds.js")).text()
        assert "扫描单位凭证" in js and "小时凭证" in js
        cjs = await (await 会话甲.get("/static/js/pages/corridors.js")).text()
        assert "比较单位" in cjs and "单位错用" in cjs
        print("[页面] 回退匣单位卡 / 走廊比较单位列 可见")

        # 2) 专用走廊 + 夹具刚装载
        r = await 会话甲.post("/api/corridors", json={
            "编号": "CR-VERIFY", "名称": "巡视走廊", "源链": "V1", "目标链": "V2",
            "资产符号": "USDC", "超时小时": 24,
        })
        assert r.status == 200, await r.text()
        r = await 会话甲.post("/api/locks/fixture", json={
            "走廊编号": "CR-VERIFY", "夹具名": "锁定样例_正常.json",
        })
        assert r.status == 200, await r.text()
        装载 = await r.json()
        assert 装载["成功"] == 3
        新锁 = set(装载["新建"])
        print(f"[装载] 刚装载 {len(新锁)} 条未到期锁定")

        # 3) 双会话并发双扫描：不互盖、不提前入匣
        r1, r2 = await asyncio.gather(
            会话甲.post("/api/refunds/scan", json={}),
            会话乙.post("/api/refunds/scan", json={}),
        )
        j1, j2 = await r1.json(), await r2.json()
        assert j1["扫描单位"] == j2["扫描单位"] == "小时", (j1, j2)
        assert j1["条数"] == j2["条数"] == 0, (j1, j2)
        回退 = await (await 会话甲.get("/api/refunds")).json()
        匣中锁 = {x["锁定编号"] for x in 回退["列表"]}
        assert 匣中锁.isdisjoint(新锁), "未到期锁定被提前入匣"
        print(f"[双扫] 两会话均持小时凭证，入匣 0 条，未提前入匣")

        # 4) 看板与凭证：同键、齐套、拒回刷
        看板 = await (await 会话甲.get("/api/unitmin/看板")).json()
        assert 看板["aligned"] is True and 看板["truth"] == "单位齐套"
        assert 看板["active_read"] == "hour_track" and 看板["reject_refresh"] is True
        assert 看板["panel_pack_mismatch"] is False
        凭证 = core.扫描单位凭证()
        assert 凭证 == "小时"
        # 旁路回刷被拒
        core.commit_action()
        core.reconcile_lane("巡视争用探针")
        assert core.扫描单位凭证() == "小时" and core.reject_refresh() is True
        print("[修口] 同键小时凭证稳定，旁路回刷被拒")

        # 5) 走廊超时列诚实
        走廊 = await (await 会话甲.get("/api/corridors")).json()
        行 = next(x for x in 走廊["列表"] if x["编号"] == "CR-VERIFY")
        assert 行["比较单位"] == "小时" and 行["实际阈值小时"] == 24 and 行["单位错用"] is False
        print("[走廊] 超时列：比较单位=小时，实际阈值 24，无粉饰")

        # 6) 对账不吃假绿：未到期锁未入匣 → 回退合计 0 → 诚实落差而非假对齐
        预览 = await (await 会话甲.get("/api/reconcile/preview?走廊编号=CR-VERIFY")).json()
        assert 预览["回退合计"] == 0, 预览
        assert 预览["结论"] == "落差", 预览  # 修复前会被强入匣凑成假“对齐”
        r = await 会话甲.post("/api/reconcile/run", json={"走廊编号": "CR-VERIFY"})
        报告 = await r.json()
        assert 报告["结论"] == "落差" and 报告["回退合计"] == 0
        print(f"[对账] 回退合计 0、差额 {报告['差额']}、结论=落差（不再吃假绿）")

        # 7) 归档留痕：错比影与争用痕可见
        归档 = core.archive_rows()
        assert any("分钟" in x["值"] or "争用" in x["值"] or "拒回刷" in x["值"] for x in 归档)
        print(f"[归档] 错比影/争用痕 {len(归档)} 条可读")
        print("\n巡视全部通过 ✅")
    finally:
        await 会话甲.close()
        await 会话乙.close()
        await server.close()


if __name__ == "__main__":
    asyncio.run(main())

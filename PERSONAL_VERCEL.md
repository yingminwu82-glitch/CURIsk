# 个人 Vercel 部署：ABC 六 Agent

- 项目：`akane-9366/curisk-abc`
- 生产地址：**https://curisk-abc.vercel.app/?integration=1**
- 只分享这个 production alias；`https://curisk-xxxxx-akane-9366.vercel.app` 这种每次部署生成的 URL 受 Vercel Authentication 保护，打开会看到 Vercel 登录/黑屏，不是系统页面。
- 当前登录账号：`1686094177-8511`
- 代理：`http://127.0.0.1:33210`（每开一个新的 PowerShell 都要重新设置）
- 目录：`D:\1A个人\比赛\CURisk_personal\CURisk`（已 link 到这个个人项目）

## 重新部署

```powershell
$env:HTTP_PROXY="http://127.0.0.1:33210"
$env:HTTPS_PROXY="http://127.0.0.1:33210"
cd D:\1A个人\比赛\CURisk_personal\CURisk
npx --yes vercel@latest --prod --yes
```

## 已验证

- `/`、`/api/health`、`/gateway/health`、`/member-b/health`、`/agent1/health` 均 200
- Gateway upstreams 全部 ok
- Integration 页面默认公司：ABC Trading Limited（ENT-ABC）
- 一键运行成功：40 docs → 17 events / 36 evidence → Agent 5 73.33 → Agent 6 CRITICAL → 5 HIGH alerts
- 公网 B 接口：
  - `/member-b/evidence/{event_id}/graph` → 12 nodes / 12 edges
  - `/member-b/evidence/{event_id}/claims` → default_status / liquidity_status

## 注意

- 这是个人独立项目，不会更新团队原有的 `https://curisk.vercel.app`。
- 团队项目仍在 C 的 Vercel team 下；如果登录账号没有 team 权限，`vercel project ls` 会报 `Not authorized`。
- 如果希望所有队友在同一个正式项目里协作，仍然需要 C 把 `1686094177-8511` 加入 `curisk` 所在 team，或者由 C 合并这次改动。
- 这个目录已经 link 到个人项目；不要在团队项目目录 `D:\1A个人\比赛\CURisk` 里直接执行 `vercel --prod`，除非你已经获得团队权限。

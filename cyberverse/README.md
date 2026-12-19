# CyberVerse 静态部署包

模式（HW 2026-12-19 23:48）：网页 GitHub + Cloudflare 静态托管，需要资源时再去真机（Dot 物理机）。与 viral-remake 同模式。

- `index.html`：自有静态壳（未执行上游代码），后端地址可配置（输入框/localStorage/`?api=`），5 秒健康轮询 `/api/v1/health`，真机离线/重启提示+自动重连，上线后可进入。
- 完整前端：上游 `frontend/` 为 Vue+Vite，`VITE_API_BASE` 已支持指向真机（默认 `/api/v1`，dev proxy localhost:8080 的 /api 与 /ws）。HW 批准执行上游代码后：`npm run build`（base 设 `/cyberverse/` 或独立 Pages 项目根目录），产物替换本目录；GPL-3.0 保留许可与署名。
- 真机后端：Go API :8080（/api/v1、/ws）+ inference + WebRTC 8443/TURN；云端模型优先（免费池），不用 Ollama。
- 待推：本目录全部文件推 MuseWorkspace 仓库即 Cloudflare 自动部署（路径 /cyberverse/）；或建独立 Pages 项目根目录 cyberverse。

## 2026-12-19 上游 Vue 前端已构建替换壳
- 后端：InstaBox muse-office（免费，4核/8G，30分钟闲置挂起/单次最长480分钟），公网 https://8080-agreyezoeym65oyzhvqg6wzfvi.instabox.tech （/api/v1/health）
- 语音版：avatar 关；LLM Kilo 免费网关免 key（upstage/solar-mini-4-5-free）；ASR faster-whisper base CPU；TTS edge-tts zh-CN-XiaoxiaoNeural。不用 Ollama，无付费 key。
- 前端构建时 VITE_API_BASE/VITE_WS_BASE 指向上述后端；后端地址变更需重构建。
- 注意：后端公网端口无鉴权（CyberVerse 本身无登录），仅自用分享链接；盒子挂起后需唤醒并跑 /data/home/cv-start.sh。

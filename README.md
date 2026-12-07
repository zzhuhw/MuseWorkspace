# Muse 可视化工作台

数字员工三层企业总部可视化空间（Three.js 真 3D 玻璃幕墙效果）：

- 一楼：大堂 + 执行层（六线工位、TikTok 角落、前台/沙发区/茶水台）
- 二楼：运营层（总经理办公室、会议室、研发区 技术/质检/Bazi、吧台、直播间）
- 三楼：董事长专属层（玻璃大办公室 + 开敞露台，整层无员工工位）

大堂通高大屏（2048×860 画幅）显示四个主数字和实时时钟，数据 10 秒刷新、按日期每日更新（当前为演示数据，待接入 Agent Harbor 网关真实数据）。巡场动线：三楼办公室门口 → 一楼工位区 → 正对大屏停 3 秒 → 二楼（总经理 → 吧台 → 直播间 → 研发区）→ 返回三楼；茶歇动线固定上二楼。

在线地址：https://museworkspace.zzhuhw.workers.dev
GitHub Pages 镜像（大陆访问备用）：https://zzhuhw.github.io/MuseWorkspace/

项目链接：Codex、Orca、OpenCode、Agent Harbor。

## 效果图

桌面端默认视角（三层玻璃总部 + 大堂通高大屏）：

![桌面端效果图](docs/screenshots/desktop.png)

手机竖屏（大屏四个主数字清晰可读）：

![手机竖屏效果图](docs/screenshots/mobile.png)

## 源码结构

```
src/
  index.html            页面入口（引用下面的样式与脚本）
  css/styles.css        全部样式
  js/main.js            应用逻辑：三层总部场景、机器人数字员工、巡视动线、大屏绘制与数据刷新
  vendor/three.bundle.js  Three.js 库打包文件（MIT，含 OrbitControls 等 addons）
index.html              部署用单文件构建（把 src 的样式、脚本与库内联成一个文件，供 Cloudflare 直接发布）
flat.html               早期平面版页面
```

本地运行源码版：

```bash
cd src
python3 -m http.server 8000
# 浏览器打开 http://localhost:8000
```

## 部署

纯静态站点，无构建步骤。根目录 `index.html` 即部署文件：

- GitHub：本仓库
- Cloudflare：连接本仓库（Worker 服务 museworkspace），推送到 main 后自动发布到 https://museworkspace.zzhuhw.workers.dev
- 平面版保留在 https://museworkspace.zzhuhw.workers.dev/flat.html

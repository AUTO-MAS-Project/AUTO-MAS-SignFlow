# Changelog

本仓库遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [0.1.1] - 未发布

`0.1.0` 已用于拆包前的五包树，四包首发沿用不了这个号，因此下一版为 `0.1.1`。

### Added

- 新增 `.github/workflows/publish.yml`：打 `vX.Y.Z` 标签后在一次作业里依次构建四个包、校验元数据并用 PyPI 受信发布统一上传。
- 核心插件对外提供 `signflow.sign` 服务（`run_sign_in(force)`），供 AUTO-MAS 本体接线签到触发。
- 四包发行物随包携带 `LICENSE` 与 `NOTICE.md`，安装后仍能看到许可与第三方来源声明。
- 新增 `scripts/check_versions.py` 与 CI 步骤：四包版本号不一致时直接失败，避免混装发布。
- 新增契约探针测试：本地平台协议入口被改名或删函数时，测试先失败，而不是线上签到才报错。
- 森空岛、米游社、库街区、塔吉多、云原神与米游社扫码六个平台协议实现移入核心插件（约 6.2k 行），插件不再经宿主门牌转发。
- 核心插件新增自带的整页界面 `ui/index.html`（账号、签到、便笺、抽卡、Token 五个页签）：随包分发 `ui/manifest.json` 挂到宿主 `settings` 与 `tools` 两个 surface，页面经宿主面板桥 `panel.request` 调用 `/api/plugin/signflow/*`，脱离宿主时回退到直连同源路由。

### Changed

- 整页界面的插件自有路由由 `/api/plugin/signflow/ui` 改为 `/api/plugin/signflow/page`：`ui` 前缀被宿主保留给 manifest 资源分发，占用它会让插件装载直接失败。
- 签到执行并入核心插件 `signflow`：账号遍历、平台调用、凭据回写与完成日期标记不再跨插件调用，`signflow-sign` 包随之移除，发布改为四包 lockstep。
- 插件不再依赖宿主私有模块：账号存储、签到平台注册表、森空岛结果归一化、社区 HTTP 客户端与全部平台协议实现随核心插件分发，宿主 `app/tools/common/community/` 可以整体移除。
- 账号字段改读宿主 `GameSign_Accounts`，依赖下限改为 `auto-mas-core>=5.10.0b1,<6`：更低的宿主既没有该字段，也没有 `tools_common_community_providers` 门牌，装得上但用不了。
- 插件词表统一为 `i18n/zh-CN.json`、`en-US.json`、`ja-JP.json`，并补齐日语。
- 核心插件的五个写端点（抽卡读取、凭据刷新、短信登录三步）增加来源校验：只接受本机请求，跨站来源或冒用其它插件面板身份一律 403。
- 日常便笺采集（平台协议、角色发现、并发查询、串行锁与 300s / 30s 两级缓存）从 AUTO-MAS 本体迁入 `signflow-notes`，插件不再向宿主转发，不依赖 `signflow.activity`。
- 核心插件下线 `signflow.activity` 服务与对应实现，只保留 `signflow.community`；便笺插件改为依赖账号与凭据门面。
- 签到并发加上限：一轮最多同时跑 4 个平台请求，多账号时不再一次性把社区接口打满。
- 抽卡读取的锁按账号拆分：A 账号翻页时 B 账号仍可读取，写回存档仍串行。

### Fixed

- 修复开启自动签到后插件无法停用、重载或卸载的问题：每日循环原本挂进宿主背景任务组，而宿主拆卸前只等不取消，常驻任务会永久判定「仍有后台任务在运行」；现在调度器自持任务，并在停用、卸载、拆卸时取消。
- 修复插件设置里的「日常便笺缓存有效期」不生效：该配置原先既被隐藏、也没有消费方，便笺缓存固定 300 秒；现在设置项可见，取值经核心门面传给便笺插件，失败时仍退回 300 秒。
- 修复抽卡存档里一条坏记录就让查询和读取双双失败的问题：坏记录按条跳过，整份无法解析时先留带时间戳的备份再按空档继续，写回前同样先备份。
- 修复明日方舟单个卡池里一条异常记录导致整池结果丢弃的问题：逐条跳过并汇总告警；卡池数量超过上限时明确提示被截断，不再静默少读。
- 修复森空岛角色登录后未校验记录会话就继续读取的问题：缺少 `ak-user-center` 会话时直接提示重新绑定，而不是返回一堆看不懂的空结果。
- 修复便笺查询在核心插件停用时回 500 的问题：现在回 400 并说明「游戏社区核心插件未启用」。
- 修复便笺查询刷新出的森空岛凭据被丢弃的问题：新凭据会写回账号组，写回失败只告警、不影响查询结果。
- 修复只读端点（便笺查询、抽卡查询/游戏列表、凭据盘点）没有来源校验的问题：与写端点一致，只接受本机页面调用。
- 修复抽卡读取在 UID 为空时返回框架 422 的问题：改由业务层回 400，与其它接口的 `code/message` 契约一致。
- 修复抽卡存档不识别版本号的问题：来自更新版本的存档会先备份并明确提示，不再按旧模型读取或写回覆盖。
- 修复插件整页在宿主里只显示静态外壳、十秒后被打回默认设置表单的问题：宿主给插件页面下的 CSP 只放行 `ui/` 下的同源脚本，页面里的内联 `<script>` 和 `<style>` 会被整段拦掉，面板桥因此握手超时；现在样式与逻辑拆到 `app.css`、`app.js` 两个外部资源。

## [0.1.0] - 2026-11-20

### Added

- 新增 `signflow` 核心插件骨架，提供账号与社区数据门面服务 `signflow.community`。
- 新增 `signflow-notes` 日常便笺、`signflow-gacha` 抽卡记录、`signflow-token` Token 获取三个附属插件骨架，均依赖核心插件服务。
- 核心插件新增 `signflow.activity` 服务与 `POST /api/plugin/signflow/notes/query` 代发端点。
- `signflow-notes` 日常便笺插件接通核心插件，输出与前端 `ActivitySnapshot` 一致的驼峰投影。
- `signflow-gacha` 抽卡记录插件落框架：记录模型、本地存档、森空岛明日方舟寻访协议与保底统计。
- 核心插件新增 `GET /api/plugin/signflow/gacha/games`、`POST /api/plugin/signflow/gacha/query`、`POST /api/plugin/signflow/gacha/fetch` 三个代发端点。
- `signflow-gacha` 抽卡记录读取只由用户手动触发，不排定时任务、不在启用时预热，避免频繁请求触发风控。
- `signflow-token` Token 获取插件落地：凭据状态盘点与刷新写回，森空岛 / 米游社 / 塔吉多可自动续期，其余平台如实报告暂不支持。
- 核心插件新增 `POST /api/plugin/signflow/token/status`、`POST /api/plugin/signflow/token/refresh` 两个代发端点。
- `signflow-token` 新增库街区短信登录：自带极验（滑块本地识别、图标可选云码）、发码与换凭据，登录结果直接写回账号组。
- 核心插件新增 `POST /api/plugin/signflow/token/login/open`、`/send`、`/submit` 三个代发端点。

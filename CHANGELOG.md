# Changelog

本仓库遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [0.1.1] - 未发布

`0.1.0` 已用于拆包前的五包树，四包首发沿用不了这个号，因此下一版为 `0.1.1`。

### Added

- 新增 `signflow.handoff`：首次启用时一次性继承旧宿主 `GameSign` 的自动签到、通知与启动触发开关，写 `Handoff.SwitchesApplied` 后不再覆盖用户在插件里的后续选择；交接失败不写标记，下次启用重试。
- 新增 `Sign.RunOnStartup` 配置与启动签到任务：仅当自动签到和启动签到同时启用时执行一次，失败只记日志，不阻塞插件启用。
- 新增 `GET /api/plugin/signflow/metadata`：返回稳定平台 ID、凭据字段、标签键与 Token 动作表，以及便笺/抽卡/Token 能力状态，不访问上游、不读凭据原文。
- 新增 `ui/panel.js` / `ui/panel.css` 的 panelApi 2 面板：账号 CRUD、凭据编辑、签到设置、立即签到与强制重签、最近结果、便笺查询、抽卡查询/读取、Token 状态/刷新/库街区短信登录。
- 新增 `.github/workflows/publish.yml`：打 `vX.Y.Z` 标签后在一次作业里依次构建四个包、校验元数据并用 PyPI 受信发布统一上传。
- 核心插件对外提供 `signflow.sign` 服务（`run_sign_in(force)`），供 AUTO-MAS 本体接线签到触发。
- 四包发行物随包携带 `LICENSE` 与 `NOTICE.md`，安装后仍能看到许可与第三方来源声明。
- 新增 `scripts/check_versions.py` 与 CI 步骤：四包版本号不一致时直接失败，避免混装发布。
- 新增契约探针测试：本地平台协议入口被改名或删函数时，测试先失败，而不是线上签到才报错。
- 森空岛、米游社、库街区、塔吉多、云原神与米游社扫码六个平台协议实现移入核心插件（约 6.2k 行），插件不再经宿主门牌转发。
- 核心插件新增自带的整页界面 `ui/index.html`（账号、签到、便笺、抽卡、Token 五个页签）：随包分发 `ui/manifest.json` 挂到宿主 `settings` 与 `tools` 两个 surface，页面经宿主面板桥 `panel.request` 调用 `/api/plugin/signflow/*`，脱离宿主时回退到直连同源路由。

### Changed

- 插件 UI 清单升级到 `panelApi: 2`，`settings` 与 `tools` 共用 `panel.js`；旧 `index.html` / `app.js` 保留为 `/api/plugin/signflow/page` 兼容页，但不再进入宿主的 v2 挂载路径。
- 平台注册表新增稳定 `platform_id` 与 `label_key`：`skland`、`miyoushe`、`cloud_genshin`、`kuro`、`taygedo`，供面板与外部消费者使用，不再依赖中文平台名做标识。
- Token 插件新增 `signflow.token.capabilities` 服务与 `TOKEN_ACTIONS` 能力表；旧 Token 插件缺少该服务时，metadata 仍报 `token: ready`，但动作留空。
- 便笺写回改为条件写回：读取发起查询时的旧值并随保存传入 `expected`，用户等待期间修改或清空凭据时保留用户新值。
- 整页界面的插件自有路由由 `/api/plugin/signflow/ui` 改为 `/api/plugin/signflow/page`：`ui` 前缀被宿主保留给 manifest 资源分发，占用它会让插件装载直接失败。
- 签到执行并入核心插件 `signflow`：账号遍历、平台调用、凭据回写与完成日期标记不再跨插件调用，`signflow-sign` 包随之移除，发布改为四包 lockstep。
- 插件不再依赖宿主私有模块：账号存储、签到平台注册表、森空岛结果归一化、社区 HTTP 客户端与全部平台协议实现随核心插件分发，宿主 `app/tools/common/community/` 可以整体移除。
- 账号存储迁到插件自己的 `data/signflow/accounts.json`（DPAPI 加密凭据），宿主 `GameSign_Accounts` 字段随社区迁移删除；依赖下限保持 `auto-mas-core>=5.10.0b1,<6`，该版本仍提供插件门牌与协议版本 `6`。
- 插件词表统一为 `i18n/zh-CN.json`、`en-US.json`、`ja-JP.json`，并补齐日语。
- 核心插件的五个写端点（抽卡读取、凭据刷新、短信登录三步）增加来源校验：只接受本机请求，跨站来源或冒用其它插件面板身份一律 403。
- 日常便笺采集（平台协议、角色发现、并发查询、串行锁与 300s / 30s 两级缓存）从 AUTO-MAS 本体迁入 `signflow-notes`，插件不再向宿主转发，不依赖 `signflow.activity`。
- 核心插件下线 `signflow.activity` 服务与对应实现，只保留 `signflow.community`；便笺插件改为依赖账号与凭据门面。
- 签到并发加上限：一轮最多同时跑 4 个平台请求，多账号时不再一次性把社区接口打满。
- 抽卡读取的锁按账号拆分：A 账号翻页时 B 账号仍可读取，写回存档仍串行。

### Fixed

- 修复刷新结果迟到会覆盖用户新凭据的问题：刷新在等上游响应时，用户可能在账号页清空或替换同一字段；原实现返回后无条件写回，会把用户的操作盖掉。现在写回在同一把存储锁内比较刷新开始时的旧值，值已被改过就保留新值，并在结果里如实报告「刷新期间凭据已被修改，已保留新值，本次结果未写回」。
- 修复凭据刷新与短信登录写错存储的问题：新 token 原先写进宿主配置（新版宿主已无该字段），刷新后仍读旧值，塔吉多凭据成对轮换后会直接掉号；现在统一写回核心插件的 `save_credential`。
- 修复签到没有重入保护的问题：定时触发与手动签到同时到达会并发跑同一批账号并互相覆盖轮换凭据；现在手动请求立即提示「正在执行，请稍后重试」，定时触发则排队等手头这轮跑完再按正常去重规则执行，不会把当天这次签到让给明天。
- 修复账号文件读-改-写不是原子操作的问题：并发刷新凭据与界面改账号会丢更新；`upsert` / `remove` 改为整段持锁。
- 修复抽卡页游戏下拉框全是 `undefined` 的问题：后端返回的是游戏标识列表，前端却当成对象数组渲染。
- 修复宿主 CSP 丢弃内联样式导致抽卡列表不滚动、输入框变窄的问题：样式移入 `app.css`。
- 修复调度循环异常退出会连带停用/重载失败的问题：循环体捕获异常后继续，`stop()` 不再把残留异常抛给宿主。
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

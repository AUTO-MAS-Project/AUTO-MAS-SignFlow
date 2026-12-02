# SignFlow

AUTO-MAS 的游戏社区插件集合。游戏社区的能力按「一核心三附属」拆分：

- 核心插件承担签到执行（账号遍历、平台调用、凭据回写）、账号管理与社区接口调用；
- 宿主 AUTO-MAS 只负责签到的触发时机、结果落盘与通知，通过 `signflow.sign` 服务调用核心插件；
- 便笺、抽卡记录、Token 获取是三个二级附属插件，按服务名依赖核心插件。

| 目录 | 发行包 | 插件 ID | 作用 |
| --- | --- | --- | --- |
| `packages/signflow` | `signflow` | `signflow` | 游戏社区核心插件：签到、账号、平台协议与社区数据门面 |
| `packages/signflow-notes` | `signflow-notes` | `signflow_notes` | 日常便笺（游戏内体力、委托、派遣等完整内容） |
| `packages/signflow-gacha` | `signflow-gacha` | `signflow_gacha` | 抽卡记录（首批仅森空岛明日方舟） |
| `packages/signflow-token` | `signflow-token` | `signflow_token` | Token 获取（扫码 / 短信 / 账密），受神秘入口授权门禁 |

附属插件按服务名依赖核心插件，核心插件未启用时它们无法启用：

| 附属插件 | 依赖的服务 | 说明 |
| --- | --- | --- |
| 日常便笺 | `signflow.community` | 只读便笺查询：自带采集实现，只借账号投影与凭据字段名 |
| 抽卡记录 | `signflow.community` | 需要账号与平台凭据 |
| Token 获取 | `signflow.community` | 需要读写账号与凭据 |

签到执行在核心插件内，并对外暴露 `signflow.sign`（方法 `run_sign_in(force)`），
供 AUTO-MAS 本体接线；六个平台协议实现也随核心插件分发（`signflow/protocols/`），
宿主不再内置社区协议。

## 前端在哪里

插件自带面板：`packages/signflow/src/signflow/ui/`，由 `ui/manifest.json` 声明。
AUTO-MAS#2312 起宿主改用原生 Vue 挂载（`panelApi=2`），入口是 `settings.js`：一段 classic
script，把组件挂到 `globalThis.__AUTO_MAS_PLUGIN_MODULE__`，宿主渲染时只传一个 `panel` prop。
脚本按 `panel.groups` 渲染配置组，数据一律走 `panel.request` 打 `/api/plugin/signflow/*`，
平台与签到目标的名字取 `/metadata` 给的 labelKey，所以脚本里没有平台字面量，也没有写死接口地址。
`tools` 面在宿主锁定时只读，保存、改名、删除这些写操作都不出现。

旧整页 `ui/index.html` 与 `app.js`/`app.css`、以及它的 `/api/plugin/signflow/page` 路由按计划
保留到 `0.1.2`（外部可能已收藏），清单已不再引用它们。宿主主程序的
`frontend/src/views/gamesign` 已随社区迁移删除。

## 安装

插件只能装进 AUTO-MAS：`auto-mas-core` 只在宿主内合成，PyPI 上没有这个包，
直接 `pip install` 四包里的任何一个都会因为解析失败而装不上。

- 常规路径：在 AUTO-MAS 的插件市场里安装。市场目录需要先收录这四个插件；
  在收录完成前，可以设置环境变量 `AUTO_MAS_PLUGIN_EXTRA_PACKAGES=signflow,signflow-notes,signflow-gacha,signflow-token`，
  让市场按 PyPI 上的同名发行包补出条目。
- `signflow-token` 命中宿主的受控插件名单：没有在「神秘入口」解锁时，市场里看不到、
  装了也启用不了。这是宿主的有意门禁，不是插件故障。
- 四个包的版本同进同退；`0.1.0` 已用于拆包前的五包树，四包首发从 `0.1.1` 开始。

## 源码联调

```powershell
python scripts/link_dev.py --auto-mas D:\path\to\AUTO-MAS
```

`--auto-mas` 指向**宿主仓库根目录**（该目录下应能看到 `app/` 与 `plugins/`），
不是本仓库。脚本会在 `AUTO-MAS/plugins/` 下为四个包建立目录联接（该目录已被主仓
`.gitignore` 忽略）。用 `--unlink` 撤销；目标目录不是联接时会报错而不是删除用户文件。

## 构建

```powershell
python -m pip install "build==1.6.1" "twine==7.0.0"
python -m build --outdir dist packages/signflow
```

四个包分别构建、分别发布到 PyPI；附属包通过 `signflow>=0.1.1,<0.2` 依赖核心包。
构建产物里已带 `LICENSE`、三语 `i18n/*.json` 与 `py.typed`，可用
`python -m twine check --strict dist/*` 自检。

## 发布

四个包同版本发布（lockstep）：先把四个 `packages/*/pyproject.toml` 的 `version` 与
`CHANGELOG.md` 一起改到同一版本，再打 `vX.Y.Z` 标签推送，`.github/workflows/publish.yml`
会在一次作业里依次构建四个包，校验元数据后用 PyPI 受信发布统一上传。

首次发布前，仓库维护者需在 PyPI 为 `signflow`、`signflow-notes`、`signflow-gacha`、
`signflow-token` 各配置一次受信发布者（Environment 填 `pypi`），
仓库侧不需要保存任何 PyPI 密钥。

插件包声明 `auto-mas-core>=5.10.0b1,<6`：这一版宿主仍提供插件门牌，插件协议版本为 `6`；
社区账号字段 `GameSign_Accounts` 已随本插件迁出宿主配置，改由插件自己的
`data/signflow/accounts.json` 持有。

## 许可证

AGPL-3.0-or-later，见 [LICENSE](LICENSE)。第三方来源与许可见 [NOTICE.md](NOTICE.md)。

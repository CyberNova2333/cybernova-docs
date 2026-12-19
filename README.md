# CyberNova Docs

[English](README.en.md) | 简体中文

CyberNova 项目的统一静态文档发布中心（https://docs.cbnv.me/）。入口复用项目共享 VitePress 主题；项目正文仍由所属仓库独立维护。

## 自动发布

- `manifests/projects.json` 是显式公开来源白名单；新增项目必须核实公开授权。原有 `manifests/snapshots.json` 仅为首期可信种子，不再手工更新。
- 来源项目在 main 文档变更时运行 `.github/workflows/docs-pages.yml`，调用本仓 `build-snapshot.yml`。从固定提交隔离导出文档和许可文件；适配子路径并构建 VitePress，再封装为内容寻址 ZIP。代码只在读权限构建 Runner 内执行。
- 独立发布 job 只 checkout 中央工具，验证编译归档后，使用来源仓库自己的 GITHUB_TOKEN，将 ZIP 上传至该来源仓库的预发布 Release `docs-snapshots`。不覆盖已有快照；只在完整资产确认后更新 Release 正文的机器可读指针。普通 PR 不发布。
- 来源发布成功后，由独立通知作业主动触发中央 workflow_dispatch（不使用 schedule）。中央读取公开源指针、GitHub 资产摘要、当前 main 祖先关系与最后已发布清单。仅选择前进版本；拒绝重写、损坏、缺失或退回已发布版本。旧种子仅用于尚未生成新快照的来源。
- 中央 CI 串行组装每个项目的独立路径与统一入口；无变化跳过 Pages 部署。无跨仓写入、无需共享 PAT。生成文件不进入 Git 历史。
- 任一已选快照校验失败，整个发布失败，已发布 Pages 不受影响。自动构建失败不会替换上次有效源指针。通知失败会重试；收到线上来源提交确认才视为送达。超时可重跑失败的通知作业，无需重建快照。
- 公开站点共享 Origin，仅允许可信文档代码；不发布 Service Worker、登录系统、密钥或私有源码。私有来源必须另行批准公开范围与设计权限，不自动加入。Weftale 已获批准的文档构建产物通过其现有公开 Pages 的 `/central-docs-transfer/v1/` 专用通道移交，中央不读取私有仓库。来源侧验证 main 祖先关系与递增运行序号，中央核验固定 HTTPS 地址、文件尺寸、SHA-256 和序号；通知仍由已配置的专用 App 发出。体验站复用原域名时，由唯一的 Pages 部署同时生成体验产物与固定归档路径；只有明确选择独立移交通道时才执行下文的切换门禁。
- 中央不为任意旧域名自动配置重定向；来源项目获准的旧文档入口兼容由各自完整发布产物负责。旧域名停用与 Demo 切换仍独立进行。

## 文档与网页体验入口

中央目录始终保留各项目的中英文文档入口。经核实并获准的网页体验在同一项目卡片中单独展示，由 `manifests/projects.json` 的 `demoUrl` 与 `demoMode` 显式登记；不会根据旧首页域名自动推断。URL 只能是对应项目的 HTTPS 根域，模式采用已有的 `native`、`playground` 或 `sandbox`。需要说明预览范围时，可提供中英文 `demoLabel`。

当前登记 PageHaven、PPSSPW、PVSSPW、FrameFlow、Weftale 和 LoomWard。LoomWard 入口明确标为公开只读控制台演示，不连接访客的本机服务。Weftale 入口明确标为编辑器与运行时的网页预览，其文档继续使用获批的 Pages 归档通道；入口登记不改变项目公开状态、来源权限或快照传输。没有体验登记的后端项目、系统工具仍只显示文档入口。中央不托管应用文件、不启动后端，也不改变任何来源快照。

## 一次性事件凭据配置

推荐创建专用 GitHub App，仓库权限仅 Actions: write，安装范围仅 CyberNova2333/cybernova-docs；不配置 Contents 写权限，不启用 Webhook。生成私钥后在本机运行：

    python3 scripts/configure-dispatch.py --mode app --private-key-file /path/to/app-private-key.pem

脚本通过本机已授权的 gh CLI 将 App 凭据加密保存到批准来源的 Actions Secrets，不输出私钥。通知作业每次仅为中央仓库生成短期安装令牌。也可使用仅中央仓库 Actions: write 的 fine-grained token，运行脚本的 --mode token；禁止使用广权限个人 CLI token。未配置时来源快照仍可生成，但通知步骤会明确警告未接通，需手动触发中央站作为临时恢复入口。

普通 PR 不取得这些凭据。所有来源工作流固定中央可复用工作流的完整提交 SHA，内部检出同一工作流提交；升级中央构建协议需审查后更新来源引用。

## 聚合校验记录与目录版本

目录中的“本页文档快照”来自本次组装选定的精确来源提交，另列 Pages 移交序号（如适用）。构建时同一份 selection 同时生成页面常量和 `catalog-selection.json`；组装器逐字段比对两者，拒绝将不同选择的目录与项目正文混合发布。

全部快照的来源、尺寸、SHA-256、归档路径、许可和站内链接校验通过后，组装器写入独立的 `validation-receipt.json`，记录真实 UTC 聚合校验时间、中央提交、完整来源身份及 `snapshots-v2.json` 原始字节摘要，再原子切换完整站点。该时间不是来源项目更新时间；既有严格快照清单格式保持不变，任何失败仍保留旧站。

浏览器只在同源请求这两份公开记录，使用 8 秒总超时与每份 64 KiB 上限，拒绝重定向、未知格式、未知项目、无效身份、缺失或异常未来时间，以及摘要或两份记录身份不一致。卡片状态只表示本页选择与已公布快照一致、已公布身份变化、缺少记录或暂时无法核对。不会据年龄设置过期时间，也不推断尚未发布的上游状态。禁用 JavaScript 时仍可阅读静态来源提交、文档链接及回执链接，但不执行联网比较。

## 本地验证

先运行不依赖网络的协议与目录状态测试：

```sh
python3 -m unittest discover -s tests -v
node --test tests/test_publication.mjs
python3 scripts/assemble.py --validate-only
```

对当前已公布版本生成一份选择，并让目录和组装器使用同一输入：

```sh
python3 scripts/assemble.py --reconcile --plan-only --force
pnpm --dir portal install --frozen-lockfile --ignore-scripts
DOCS_SELECTION=.build/selection.json pnpm --dir portal run docs:build
python3 scripts/assemble.py --selection .build/selection.json
```

联网 reconcile 使用已授权 GitHub CLI 读取公开发布记录与线上清单。命令仅组装，不修改远端；已有完整缓存时，最后一步可追加 `--offline`。必须在 selection 更新后重新构建目录；默认种子构建不能直接配合另一份 reconcile 选择。

若只验证首期锁定种子，可不设置 `DOCS_SELECTION` 构建目录，再运行 `python3 scripts/assemble.py --offline`，但需要这些种子的完整本地缓存。这不代表已核对当前线上发布。

## 许可

原创文档内容 CC BY-SA 4.0；中央原创基础设施 MIT。复用的共享主题保留原有 AGPLv3 及适用附加条款，字体和 Anime.js 等第三方资产继续遵循原许可。见 [LICENSE.md](LICENSE.md) 和 [ASSETS_LICENSES.md](ASSETS_LICENSES.md)。

完整发布清单为 `/snapshots-v2.json`；`/snapshots.json` 保留原十个公开项目的兼容回执，避免已固定 SHA 的来源通知器因新增受限归档来源而失败。Weftale 首期种子仅含编译后的公开文档与文档专属许可说明，源码和完整内部资产清单留在来源项目。

## 归档类别与仓库可见性

各来源共用 `compile-snapshot.yml`，在只读 Runner 中隔离导出、构建和校验 ZIP。清单中 `public: true` 的项目必须来自公开仓库，通过 Release Assets 发布。Weftale 的 `public: false` 和 `transport: pages` 限定了可移交的文档产物及其固定地址。只有该条目可用 `repository_visibility` 独立登记仓库可见性，当前填 `public`，旧清单省略时按 `private` 核对。来源导出和部署前均校验 GitHub 返回的仓库身份、可见性、默认分支和 main 提交历史。Weftale 在独立 Runner 中重新校验 ZIP，再按递增序号移交并核对中央回执。保持现有域名绑定，未来体验站如需共用该 Pages 项目，必须由唯一的部署流程同时生成体验产物与固定归档路径；不能用两个相互覆盖的 Pages 部署。无需提前切换域名，也不增加任何依赖或权限。

## 可选的独立文档移交通道切换门禁（本轮不执行）

当前使用原项目 Pages 域名的公开文档归档路径。如果未来明确选择独立的默认项目 Pages 归档通道，可以使用以下既有切换工具；体验站复用原域名本身不构成强制迁移条件。该方案不扩大 Dispatcher App 权限，也不向中央仓库提供私有源码读取权限。

中央代码支持固定备用地址（GitHub Pages 默认项目路径），但项目清单仍只选择一个通道。不会自动跟随跨源重定向、根据远端响应选择任意域名，或在切换后继续信任旧体验域名。

切换前须确认体验站与独立信任页托管、域名归属、DNS 及发布授权均已就绪。先让当前来源快照与中央线上回执一致；安全迁移原自定义域名绑定与 DNS 后，运行：

    python3 scripts/check_weftale_transfer.py

检查工具只读，要求默认 Pages 地址直接返回与线上完全相同的快照清单、序号、SHA-256、归档字节及页面边界；失败不得切换清单。确认通过后将 Weftale 的 transfer_origin 替换为 transfer_base（固定默认项目 Pages 归档地址），发布中央站，并同步更新来源 CI 的固定工具 SHA、将独立 Pages 产物收窄为文档归档通道，再验证一次真正的自动通知与线上回执。旧域名不设文档重定向。迁移期间如源暂不可用，中央发布失败并保留上次有效站点，不绕过校验。

切换完成后，来源 CI 以 `pages_transfer.py stage --folder central-snapshot --site central-transfer-pages --transfer-only` 生成独立产物。输出必须为新目录，仅包含固定入口、`.nojekyll`、已验证归档与清单；不重复部署完整文档、不复制 `CNAME`。旧版工具调用仍保留兼容。

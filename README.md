# CyberNova Docs

CyberNova 项目的统一静态文档发布中心（https://docs.cbnv.me/）。入口复用项目共享 VitePress 主题；项目正文仍由所属仓库独立维护。

## 自动发布

- `manifests/projects.json` 是显式公开来源白名单；新增项目必须核实公开授权。原有 `manifests/snapshots.json` 仅为首期可信种子，不再手工更新。
- 来源项目在 main 文档变更时运行 `.github/workflows/docs-pages.yml`，调用本仓 `build-snapshot.yml`。从固定提交隔离导出文档和许可文件；适配子路径并构建 VitePress，再封装为内容寻址 ZIP。代码只在读权限构建 Runner 内执行。
- 独立发布 job 只 checkout 中央工具，验证编译归档后，使用来源仓库自己的 GITHUB_TOKEN，将 ZIP 上传至该来源仓库的预发布 Release `docs-snapshots`。不覆盖已有快照；只在完整资产确认后更新 Release 正文的机器可读指针。普通 PR 不发布。
- 中央每十分钟（以及自身 main push 或手动触发）读取公开源指针、GitHub 资产摘要、当前 main 祖先关系与最后已发布清单。仅选择前进版本；拒绝重写、损坏、缺失或退回已发布版本。旧种子仅用于尚未生成新快照的来源。
- 中央 CI 串行组装每个项目的独立路径与统一入口；无变化跳过 Pages 部署。无跨仓写入、无需共享 PAT。生成文件不进入 Git 历史。
- 任一已选快照校验失败，整个发布失败，已发布 Pages 不受影响。自动构建失败不会替换上次有效源指针。GitHub 定时任务可能延迟，更新非实时。
- 公开站点共享 Origin，仅允许可信文档代码；不发布 Service Worker、登录系统、密钥或私有源码。私有来源必须另行批准公开范围与设计权限，不自动加入。
- 旧站不配置重定向；旧域名停用与 Demo 切换仍独立进行。

## 本地验证

```sh
pnpm --dir portal install --frozen-lockfile
pnpm --dir portal run docs:build
python3 -m unittest discover -s tests -v
python3 scripts/assemble.py --validate-only
python3 scripts/assemble.py --offline
python3 scripts/assemble.py --reconcile --force
```

离线模式使用首期锁定快照，需要已下载缓存；联网 reconcile 使用 GitHub CLI 读取公开发布记录及线上清单。仅组装，不修改远端。

## 许可

原创文档内容 CC BY-SA 4.0；中央原创基础设施 MIT。复用的共享主题保留原有 AGPLv3 及适用附加条款，字体和 Anime.js 等第三方资产继续遵循原许可。见 [LICENSE.md](LICENSE.md) 和 [ASSETS_LICENSES.md](ASSETS_LICENSES.md)。

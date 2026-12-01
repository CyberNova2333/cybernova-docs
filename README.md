# CyberNova Docs

CyberNova 项目的统一静态文档发布中心（https://docs.cbnv.me/）。中央仓库只维护项目入口、批准清单与发布基础设施；项目正文仍由所属仓库独立维护。

## 发布契约

- `manifests/projects.json` 是显式公开项目白名单。新增项目须核实公开发布授权，不自动发现或克隆私有项目。
- 各项目在独立、可信构建环境中以明确的源提交构建 VitePress；先用 `git archive <commit>` 导出所需文档、许可与构建文件到新目录，禁止从含其他未提交更改的工作树生成生产快照。
- 当前子路径兼容适配使用 `python3 scripts/prepare.py --slug <slug> --commit <40位SHA> --source <隔离导出目录>`，仅修改隔离副本的 API 链接、favicon 路径和缺失翻译的语言导航。然后在导出目录中运行 `pnpm --dir docs-site install --frozen-lockfile` 和 `pnpm --dir docs-site run docs:build --base /<slug>/`。适配器摘要、文件变更前后摘要及源提交记录在每项目 `licenses/build-adaptation.json`；日后上游合入相应兼容修复后可退役适配规则。
- `scripts/pack.py` 将编译页面和实际许可通知封装为内容寻址 ZIP；例如 `python3 scripts/pack.py --slug pagehaven --commit <40位SHA> --source <干净的已构建源码目录> --out .build/cache`。它仅是打包工具，维护者仍须核实输入源提交与授权。
- 经审查后，维护者将 ZIP 上传至本仓固定 Release `docs-snapshots`（不要覆盖既有资产），并将工具输出的快照记录更新至 `manifests/snapshots.json`。摘要及来源提交是不可变的发布引用。Release 存储不受 Actions Artifact 短期保留限制；不将编译页面或项目 Markdown 副本提交 Git 历史。
- 中央 GitHub Actions 只下载并核验批准 ZIP、静态组装；不运行来源仓库代码，不持有子仓库写权限。构建 job 只读，部署 job 单独授予 Pages 和 OIDC 权限。手动运行 Publish central documentation 将完整快照发布到 Pages。
- 任何缺失或损坏快照、路径冲突、异常文件、错误静态链接等均阻止整站发布；既有 Pages 不被替换。回滚为恢复已审核的快照清单，再手动发布。
- 所有站点共享文档 Origin，不是应用安全隔离域；仅发布可信的文档代码，不部署登录系统、凭据或 Service Worker。私人项目必须先明确公开审批和授权，再设计最小产物移交，不让私有源码进入公共仓库。
- 不保留旧地址的重定向。旧 Pages 与 DNS 的下线/切换须在中央站实际 HTTPS 验收后单独实施；不将尚未上线的地址冒充已上线。

## 本地验证

```sh
python3 -m unittest discover -s tests -v
python3 scripts/assemble.py --validate-only
python3 scripts/assemble.py --offline
python3 -m http.server 8765 --directory .build/site --bind 127.0.0.1
```

首次获取已批准快照可在有 GitHub CLI 的环境运行 `python3 scripts/assemble.py`。离线模式不访问网络。

## 许可

原创说明性内容 CC BY-SA 4.0；中央原创发布基础设施代码 MIT。来源项目原有许可证及附加条款不变，已有文档授权不撤销。详见 [授权清单](ASSETS_LICENSES.md) 与 [许可范围](LICENSE.md)。

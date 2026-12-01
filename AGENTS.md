# CyberNova Docs

本仓库只维护中央文档入口、发布工具、批准清单及测试。各项目文档源文件必须在各自仓库维护；禁止在本仓保存其 Markdown 副本或手工补丁生成页面。

- 文档表达：CC BY-SA 4.0（以各来源权利人的授权范围为准）。中央原创基础设施代码：MIT。来源项目软件、字体、第三方内容及标识保留原许可；不可整站统一改授。
- 仅接受 manifests/projects.json 明确允许的公开来源和 manifests/snapshots.json 锁定的构建产物。新增项目或更换快照须经维护者审查；禁止自动公开私有仓库内容。
- 中央 CI 不 checkout、不安装、不运行任何子项目源码或归档中的程序；只执行本仓受审代码，校验 ZIP 后静态组装。发布权限与构建权限分离。
- 不将访问凭据、私有资源、原始构建缓存、源映射或源文件上传。任何一个批准快照缺失、摘要不一致或校验失败，整个发布失败，保留既有 Pages。
- `python3 -m unittest discover -s tests -v`；`python3 scripts/assemble.py --offline`（需要完整本地快照缓存）。实际 Pages 发布独立记录，不将静态检查当作线上验收。
- 提交采用 Conventional Commits（中文描述），真实署名、SSH 签名及 DCO；未经授权不得改写公开历史或推送子项目。不得修改现有 AGPL 附加条款。

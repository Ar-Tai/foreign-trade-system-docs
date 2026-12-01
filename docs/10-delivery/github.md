# 上传 GitHub 与日常协作

## 上传前

1. 解压交付包，进入包含 `README.md` 的 `foreign-trade-system-docs` 目录。
2. 运行本地文档校验，检查所有拟提交文件。
3. 由所有者选择仓库账号、名称和可见性；涉及内部设计时先用私有仓库。
4. 确认 `.github`、`.gitignore` 等隐藏目录和文件包含在提交范围中。
5. 不加入真实客户、报价、生产备份、账户资料、环境配置和密钥。

## Git 方式

在 GitHub 创建空仓库，不预先勾选生成 README、许可证和 gitignore。随后在**本交付仓库目录内**执行以下示意命令，先把远程地址替换为自己的仓库地址：

```bash
git init -b main
git status --short
git add .
git diff --cached --stat
git commit -m "docs: initialize foreign trade system documentation"
git remote add origin https://github.com/YOUR_ACCOUNT/YOUR_REPOSITORY.git
git push -u origin main
```

`YOUR_ACCOUNT` 与 `YOUR_REPOSITORY` 是待替换标识，不是已经创建的仓库。登录使用 GitHub 支持的认证方式，不把访问令牌写进 URL、命令历史或本库文件。若目录已是 Git 仓库，先检查分支与 remote，不重复初始化或覆盖既有远程。

官方操作依据：[将本地项目添加到 GitHub](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github)。

## 网页方式

也可在仓库使用 Add file 和 Upload files 上传解压后的文件。上传需要保留目录层级；不要只放一个 ZIP 或遗漏隐藏配置。网页上传有文件大小和批次数量限制，大批量目录或持续维护优先用 Git。[GitHub 文件上传说明](https://docs.github.com/en/repositories/working-with-files/managing-files/adding-a-file-to-a-repository)。

## CI 和审查

本库附有 [工作流参考模板](../../templates/docs-check.github-actions.yml)，但当前发布凭据不具备工作流写入权限，所以没有启用 GitHub Actions。模板放在 `templates`，不会自动执行。获得相应权限且仓库所有者确认启用后，可将它放入 `.github/workflows/docs-check.yml` 再提交。

启用后的设计是在 push 和 pull_request 时运行格式、链接、生成一致性、Schema、OpenAPI及文档单元测试，工作流只有 contents 读取权限，不负责发布网站或业务服务。启用后仍需查看实际 Actions 结果；本地通过不能证明远程 CI 已成功。

开启分支保护和审查规则由仓库管理员执行。提交应先建立分支，再发起 PR，说明涉及需求、业务规则和测试变化。当前文档库已由所有者授权创建公开仓库 [Ar-Tai/foreign-trade-system-docs](https://github.com/Ar-Tai/foreign-trade-system-docs)；本库不包含 GitHub Pages 或业务服务的部署，也没有代替管理员设置分支保护。

## 打包新的文档版本

本地检查通过后运行 `python scripts/package_release.py`，默认输出到 `dist/foreign-trade-system-docs-0.3.0.zip`。脚本不会替你提交、上传或发布，也不替代业务验收。

### 先审查范围，再打包

1. 执行 `git status --short` 和 `git diff`，确认只修改当前文档库。
2. 对新文件逐项审查并显式 `git add 文件路径`；不要为了打包对混有私有资料或未授权工作流的目录直接 `git add .`。
3. 查看 `git diff --cached --stat` 与 `git diff --cached`，再运行生成检查、文档校验和全部单元测试。
4. 打包后保留ZIP、外部SHA256及内部MANIFEST；必要时在全新目录解压后重跑检查。
5. 最后才按所有者确认的范围提交和上传，单独核实远程提交及Actions实际运行结果。

在Git仓库根目录，脚本使用Git索引确定**已跟踪文件名单**，读取这些文件的**当前工作树字节**；它不是已提交版本或暂存内容的精确快照。已跟踪但未提交的改动会入包，未跟踪的新文件、临时工作流不会入包。需要精确提交快照时先审查并提交，再从该提交导出到新目录打包。[Git已跟踪文件枚举依据](https://git-scm.com/docs/git-ls-files)。

在没有本地 `.git` 的导出目录，脚本检查预设顶级目录和根文件范围；这个模式没有Git审查历史，须由操作者确认其中没有私有资料。不是只要处于允许目录就可以公开。

### 保护与可复现边界

- 排除Git历史、虚拟环境、缓存、检查输出和旧ZIP；拒绝未知根文件/目录、`.env`及其变体（包括示例文件）、私钥扩展名、符号链接和Windows重解析路径。
- 文本采用有限凭据模式扫描，包括YAML和CSV。不保证检出所有令牌、个人信息、业务秘密或二进制附件内容；仍须人工审查。
- 输出ZIP和外部SHA256任一个已存在即拒绝，必须换新文件名，不能悄悄覆盖上次交付。
- ZIP固定路径顺序、时间和权限，同一输入字节及同一压缩实现可复现相同哈希；不同Python/zlib版本或CRLF/LF转换可能改变哈希。
- 内部 `MANIFEST.sha256`覆盖每个源文件，不对自身哈希；外部 `.zip.sha256`覆盖整个ZIP。校验不是数字签名，也不能证明文件来源可信。
- 解压后 `python scripts/check_docs.py`会核对清单完整性与文件哈希。修改解压后的源文件会导致清单不匹配，这是预期保护；应从受控源码重新发布，不把旧清单当成新版本证明。

ZIP元数据和压缩接口依据：[Python zipfile文档](https://docs.python.org/3.12/library/zipfile.html)。

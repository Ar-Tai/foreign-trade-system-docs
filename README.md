# 外贸业务系统文档库

以 B2B 外贸从询盘到回款的业务闭环为主，兼容跨境零售的商品、订单和物流对接。供经营负责人、产品经理、开发、测试及运维团队共同使用。

**这是需求与设计文档仓库，不是可启动的外贸软件。** 仓库提供业务规则、18 个模块规格、72 条需求与验收用例、核心 OpenAPI 契约草案、数据模型、业务模板和文档校验工具。数据库、后端、前端、支付、报关及物流系统尚未实现或接通。文档检查通过不能被表述为业务系统测试通过。

## 从这里开始

- [快速阅读路线](START_HERE.md)
- [全部文档导航](docs/index.md)
- [范围和边界](docs/01-overview/scope.md)
- [18 个业务模块](docs/03-product/index.md)
- [需求与测试追踪矩阵](docs/09-testing/traceability.md)
- [GitHub 上传与协作指南](docs/10-delivery/github.md)

## 0.2版新增 经营数据与执行手册

从[外贸经营数据与执行手册](docs/12-playbooks/index.md)进入。新增内容覆盖市场研究、24个产品簇的SKU调查切面、客户开发、报价核算、合同收款、寻源质量、物流关务、零售海外仓、财务税务、系统实施、风险售后和90天试点。

| 新增资料 | 内容与边界 |
| --- | --- |
| [贸易统计与数据缺口](docs/12-playbooks/market-data.md) | 2025年中国及全球精选统计；联合国美国2024年6个HS章的12条进口记录，非实时SKU销量 |
| [来源登记](docs/11-references/research-register.md) | 25个官方来源，20个核到正文或PDF，5个仅索引摘要或入口；均标明限制 |
| [18份岗位SOP](docs/12-playbooks/sops/index.md) | 108个操作步骤，配输入、输出、责任、证据、放行及例外条件 |
| [12份经营工作表](templates/operations/README.md) | 市场、SKU、客户、询价、报价、合同、生产、出运、关务、现金、税务和异常 |
| [报价压力测试](docs/12-playbooks/pricing.md) | 可复算虚构算例；不当作真实价格、运价或行业利润 |
| [研究数据与采集工具](data/research/README.md) | 请求、原始响应、哈希、缺失记录和显式更新流程；日常检查不访问外网 |

本轮资料核对日为2026年11月30日。未取得的国家/年份数据明确留空，不生成虚构全球排名；具体产品税率、许可证及企业实际经营数据仍须逐单核实。

## 系统业务主线

```mermaid
flowchart LR
  A[客户及询盘] --> B[报价与样品]
  B --> C[合同及销售订单]
  C --> D[采购及生产]
  D --> E[质检与库存]
  E --> F[出运与单证]
  F --> G[应收核销与成本]
  G --> H[售后与复购]
  C --> I[审批和审计]
  F --> I
  G --> I
```

## 随库资料

| 资料 | 位置 | 用途 |
| --- | --- | --- |
| 外贸系统设计文档 | [docs](docs/index.md) | 需求评审及技术设计 |
| 核心接口契约 | [openapi.json](api/openapi.json) | 接口讨论及工具导入 不代表服务已上线 |
| 品类数据 | [catalog.json](data/catalog.json) | 80 个一级品类 640 个二级细分 |
| 可阅读品类手册 | [catalog.md](docs/05-data/catalog.md) | 3840 条产品和服务示例 含交叉归类 |
| 原有 Word 手册 | [category-handbook.docx](references/category-handbook.docx) | 原始资料保留 未在本版本重新排版 |
| 模块需求源文件 | [module-specs.json](data/module-specs.json) | 生成模块文档及追踪矩阵 |
| 演示交易数据 | [demo-order.json](examples/demo-order.json) | 校验数量 金额和汇率方向 均为虚构数据 |
| 业务模板 | [templates](templates/README.md) | 报价 单证 检查及验收表 |

## 本地检查

阅读 Markdown 不需要安装软件。要运行校验，使用 Python 3.11 或更高版本，在本仓库根目录执行：

```bash
python -m venv .venv
# 按本机操作系统激活虚拟环境
python -m pip install -r requirements-docs.txt
python scripts/build_reference.py --check
python scripts/check_docs.py
python -m unittest discover -s tests -v
```

校验覆盖内部文件链接、JSON 和 YAML 解析、品类数量及编码、生成文件一致性、需求追踪、Schema、OpenAPI 以及演示算例。它不会访问真实客户、银行、海关、平台或物流服务。

## 发布边界

本库按所有者授权在 [Ar-Tai/foreign-trade-system-docs](https://github.com/Ar-Tai/foreign-trade-system-docs) 公开维护。仅包含这份外贸文档库，不含其他项目源码、生产配置、真实客户数据、银行账号或访问令牌。公开仓库不等于已选择开源许可证，许可安排仍由权利人确认。

当前发布凭据没有 GitHub 工作流写入权限，因此未启用远程自动检查。配置保留为 [GitHub Actions 参考模板](templates/docs-check.github-actions.yml)，文档检查和测试可按上面的命令在本地执行。获得相应权限并确认启用后，再将模板放入 `.github/workflows`。这些检查不代表业务应用已经开发、部署或完成验收。

文档版本：0.2.0。初始编制：2026年11月24日；研究与流程扩展：2026年11月30日。编制：小怪。

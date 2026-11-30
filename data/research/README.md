# 研究数据与更新方法

资料核对日：2026年11月30日。这里是可追溯的研究快照，不是实时价格、税率或客户数据库。

| 文件 | 内容 | 事实状态 |
| --- | --- | --- |
| [sources.json](sources.json) | 25个官方来源及适用边界 | 20个正文或PDF，5个仅索引摘要或入口 |
| [macro-2025.json](macro-2025.json) | 2025年完整年度中国与全球精选统计 | 官方数据摘录，保留原始单位和口径 |
| [comtrade-snapshot.json](comtrade-snapshot.json) | 美国2024年6个HS章全球及中国进口值 | 已取得12条；计划216条中的204条缺失 |
| [pilot原始响应](pilot-raw/CT-842-2024.json) | 公共API实际返回 | 保留汇总标记，校验文件SHA256 |
| [扩展采集记录](comtrade-verified-2023-2025.json) | HTTP 429与未请求任务 | 扩展批次未取得数据，不冒充成功 |

## 采集方案和限制

计划报告国为美国、英国、德国、法国、日本、澳大利亚；年份2023—2025；商品章39、61、62、84、85、94；流向为进口，伙伴0代表全球、156代表中国。实际只取得美国2024年样本。世界总额包含中国，不可叠加。返回H6表示使用的HS版本，不代表商品代码是六位；本次cmdCode为两位章代码。

公共接口每次预览有记录上限。脚本检查预期键、重复、维度、数值、版本和可能截断；HTTP 429时停止后续批次，保存Retry-After，不换身份或不断重试。原始响应中的空描述、重量等不填造；本次不用它们生成统计单价。

来源与服务条件：[UN Comtrade API官方说明](https://comtrade.un.org/en/api-docs)。统计数据可能修订；快照提供的是获取当时的响应，不保证来源永不变化。

## 手工更新

日常文档检查不访问外网。确有研究需要、服务额度允许并遵守返回的等待要求后，在仓库根目录显式运行：

```bash
python scripts/fetch_trade_data.py --output data/research/comtrade-next-review.json --observed-date YYYY-MM-DD
```

将日期替换成实际获取日，使用新的文件名。已有文件不覆盖。此命令只是下载，不会自动替换已审阅快照或上传GitHub。检查请求成功数、缺失键、是否截断、口径和来源条款后，再由维护者决定哪些数据成为新的正式快照，保留变更记录。

已收到限流时不要立即执行；扩大数据量可能需要按官方方式申请自己的访问额度。本库不要求提供API密钥，也不把任何密钥放进URL或版本库。

## 本地复核

```bash
python scripts/build_reference.py --check
python scripts/check_docs.py
python -m unittest discover -s tests -v
```

检查覆盖来源字段、原始响应哈希、规范化数值对应、SOP步骤和引用、虚构报价算例。它不能证明官方数据绝对无误、网页未来一直可用、某个SKU已满足法规或真实业务已经验收。

[可阅读统计表](../../docs/12-playbooks/market-data.md) · [市场研究方法](../../docs/12-playbooks/market-research.md) · [来源登记](../../docs/11-references/research-register.md)

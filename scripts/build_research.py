"""Deterministically render research sources, captured data and SOPs. No network."""
from __future__ import annotations
from decimal import Decimal, ROUND_HALF_UP
from scripts.research_tools import load, share

def generate_research(root):
    out={}
    sources=load(root,'data/research/sources.json')['sources']
    by_id={s['id']:s for s in sources}
    modes={'official_page':'官方正文','official_pdf':'官方PDF正文','official_indexed_excerpt':'官方索引摘要/入口，正文未完成核对'}
    lines=['# 研究来源与核对范围','','核对日期：2026年11月30日。定向检索权威一手资料，不声称穷尽全网。对官方正文、PDF与仅可访问的索引摘要分别标注；页面能打开不代表具体商品或交易已被批准。','',
        '下列资料用于支持统计口径、贸易概念或监管核查路线。经营评分、SOP、模板、排期及系统设计是本库方案，不能说成来源机构认可的产品或法定统一流程。','',
        '| 编号 | 机构与资料 | 本次核对方式 | 支持范围 | 限制与复核触发 |','| --- | --- | --- | --- | --- |']
    for s in sources:
        lines.append(f"| {s['id']} | {s['issuer']}：[ {s['title']} ]({s['url']}) | {modes[s['verification']]} | {s['supports']} | {s['limitations']}；复核触发：{s['review_trigger']} |")
    lines+=['','## 使用规则','','1. 统计期间、发布日期和本次获取日期分别记录，2025年数据不是2026年实时数。',
        '2. 法规有版本和适用范围；处理具体交易时复核当日有效规则与主管机关要求。',
        '3. 未访问完整正文的来源不作为逐条合规放行依据。',
        '4. 不收录付费标准全文、第三方图表或客户私有资料；短述概念并链接原始出处。',
        '5. 链接检查只能检查本地引用，不代表未来外部页面持续可访问。',
        '','[结构化来源登记](../../data/research/sources.json) · [统计与采集结果](../12-playbooks/market-data.md) · [经营手册](../12-playbooks/index.md)','']
    out['docs/11-references/research-register.md']='\n'.join(lines)

    macro=load(root,'data/research/macro-2025.json')
    china=macro['china']
    lines=['# 已核对贸易统计与数据缺口','','资料核对日：2026年11月30日。以下保留原始统计单位与年度，仅用于研究背景和方法演示，不构成选品利润预测。','',
        '## 中国2025年完整年度精选统计','',
        '金额单位：人民币亿元；增长为来源发布的同比。选取部分指标，不是全部商品或伙伴；机电、高新技术及细分商品可能交叉，禁止把不同层次加总。','',
        '| 指标 | 金额 | 同比百分比 |','| --- | --- | --- |']
    for row in china['aggregate']:lines.append(f"| {row['metric']} | {row['value']} | {row['yoy_pct']} |")
    lines+=['','| 精选出口商品 | 金额 | 同比百分比 |','| --- | --- | --- |']
    for row in china['selected_exports']:lines.append(f"| {row['product']} | {row['value']} | {row['yoy_pct']} |")
    lines+=['','| 精选目的国家或地区组 | 中国对其出口额 | 出口同比百分比 |','| --- | --- | --- |']
    for row in china['selected_partners']:lines.append(f"| {row['partner']} | {row['exports']} | {row['export_yoy_pct']} |")
    lines += ['',f"来源：[国家统计局2025年统计公报]({by_id['SRC01']['url']})。不同币种计价的增长率不可混用；表内伙伴组不构成全球完整清单。",'',
        '## 全球背景','',f"WTO网页列示：2025年国际收支口径的货物与商业服务贸易总额为{macro['world']['value']}万亿美元，同比增长{macro['world']['yoy_pct']}%，服务份额{macro['world']['services_share_pct']}%。此口径不能与中国海关货物统计直接相加。[WTO原页]({by_id['SRC02']['url']})。",'']
    data=load(root,'data/research/comtrade-snapshot.json')
    lines+=['## 联合国贸易数据库实际取得的样本','',
        f"原计划6个报告国、3个年份、6个HS章及全球/中国两种伙伴，共{data['planned_rows']}个组合。本次扩展请求遇到HTTP 429后停止；已保留美国2024年的{data['available_rows']}条记录，其余{data['missing_rows']}个计划组合缺失。不能据此生成六国排名或多年增长。",'',
        '下表金额换算为十亿美元，保留3位小数；占比为本库根据同口径值计算，保留2位小数。HS2是商品章，不是独立SKU或零售市场容量。','',
        '| HS章 | 研究用简称 | 美国自全球进口 | 美国自中国进口 | 中国占比百分比 |','| --- | --- | --- | --- | --- |']
    def billion(v):return str((Decimal(v)/Decimal('1000000000')).quantize(Decimal('.001'),rounding=ROUND_HALF_UP))
    for chapter,label in data['chapters'].items():
        pair={x['partner_code']:x['trade_value_usd'] for x in data['rows']
              if x['hs_chapter']==chapter and x['reporter_code']==842 and x['year']==2024}
        if 0 in pair and 156 in pair:
            pct=(share(pair[156],pair[0])*100).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
            lines.append(f"| {chapter} | {label} | {billion(pair[0])} | {billion(pair[156])} | {pct} |")
    lines+=['',f"来源：[UN Comtrade公共接口文档]({by_id['SRC03']['url']})与[本次实际请求]({data['requests'][0]['url']})；金额取API的primaryValue，返回分类版本H6，源记录标注isReported=false、isAggregate=true，按来源保留。",'',
        '全球伙伴值已包含中国，不可相加。来源为空的描述、重量或数量不据此补造；本次不计算单位售价。章94等标题采用研究简称，具体归类需查正式税则。','',
        '## 复算与证据','',
        '- [中国与全球统计结构化摘录](../../data/research/macro-2025.json)',
        '- [规范化样本及原始响应校验值](../../data/research/comtrade-snapshot.json)',
        '- [原始公共API响应](../../data/research/pilot-raw/CT-842-2024.json)',
        '- [扩展采集的限流记录](../../data/research/comtrade-verified-2023-2025.json)',
        '- [采集与更新方法](../../data/research/README.md)','',
        '企业尚需补充具体SKU、国家、客户需求、供应报价、费用和资金约束，才能形成可执行选品结论。缺口不影响已取得样本的结构校验，但影响研究覆盖率。','']
    out['docs/12-playbooks/market-data.md']='\n'.join(lines)

    sops=load(root,'data/operating-sops.json')['sops']
    index=['# 岗位SOP目录','','以下18份流程、108个步骤为企业执行设计，状态均为未在业务系统执行；不是官方逐字程序。时限、额度和审批角色由企业按业务配置。','',
        '| 编号 | 工作流程 | 主责 | 输入与输出 |','| --- | --- | --- | --- |']
    for s in sops:
        filename=f"{s['id']}-{s['slug']}.md"
        index.append(f"| {s['id']} | [{s['title']}]({filename}) | {s['owner']} | {'、'.join(s['inputs'])} → {'、'.join(s['outputs'])} |")
        page=[f"# {s['id']} {s['title']}",'',f"主责：{s['owner']}。状态：设计，尚未在业务应用中执行。",'',
            '## 启动条件与输入','']+[f'- {i}' for i in s['inputs']]
        page+=['','## 逐步执行','','| 步骤 | 操作 | 必须保留的证据 |','| --- | --- | --- |']
        page += [f"| {step['sequence']} | {step['action']} | {step['evidence']} |" for step in s['steps']]
        page += ['','## 输出与交接','']+[f'- {o}' for o in s['outputs']]
        page += ['','## 放行条件','',s['release_gate']+'。','',
            '## 例外与升级','',s['exception_handling']+'。',
            '','任何例外都记录事实、影响、负责人、批准权限、到期日与关闭证据。强制法律或安全要求不能由商业审批豁免。',
            '','## 时限与复核','',s['review_rule']+'。超时与业务条件不满足分别记录，不自动改成通过。',
            '',f"[详细方法](../{s['guide']}) · [工作表](../../../templates/operations/README.md) · [返回SOP目录](index.md)"]
        if s['source_ids']:
            page+=['','背景概念和核查入口：'+'；'.join(f"[{i} {by_id[i]['title']}]({by_id[i]['url']})" for i in s['source_ids'])+'。流程步骤为本库管理设计；来源核对限制见[来源登记](../../11-references/research-register.md)。']
        page+=['']
        out['docs/12-playbooks/sops/'+filename]='\n'.join(page)
    index+=['','[详细经营手册](../index.md) · [结构化SOP源文件](../../../data/operating-sops.json)','']
    out['docs/12-playbooks/sops/index.md']='\n'.join(index)
    return out

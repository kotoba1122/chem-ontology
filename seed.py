# -*- coding: utf-8 -*-
"""生成演示数据：python seed.py（会清空现有数据）"""
import os
import sys
import json
import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as P

TS = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

MOLECULES = [
    dict(name='阿司匹林', iupac_name='2-乙酰氧基苯甲酸', formula='C9H8O4',
         smiles='CC(=O)Oc1ccccc1C(=O)O', cas='50-78-2', mol_weight=180.16,
         category='小分子', owner='李研究员', tags=['抗炎药', 'NSAID'],
         description='经典非甾体抗炎药，本体内作为合成路线验证的目标分子。',
         props=[
             ('熔点', '135-136', '理化性质', 'range', '°C'),
             ('沸点', '140（分解）', '理化性质', 'text', ''),
             ('LogP', '1.19', '理化性质', 'number', ''),
             ('pKa', '3.49', '理化性质', 'number', ''),
             ('外观', '白色结晶性粉末', '理化性质', 'text', ''),
             ('溶解度', '水 3.3 g/L (25°C)', '理化性质', 'text', ''),
             ('储存条件', '避光密封，阴凉干燥处', '安全信息', 'text', ''),
             ('GHS分类', '急性毒性（经口）类别4', '安全信息', 'text', ''),
             ('纯度', '99.2', '质量指标', 'number', '%'),
             ('批号', 'ASP-240117', '质量指标', 'text', ''),
             ('供应商', '国产试剂', '质量指标', 'text', ''),
             ('核磁氢谱', '1H NMR (400 MHz, CDCl3) δ 8.11 (d, 1H), 7.62 (t, 1H)...', '表征数据', 'text', ''),
             ('质谱', 'ESI-MS m/z 181.0 [M+H]+', '表征数据', 'text', ''),
             ('文献DOI', '10.1021/jm00001a001', '文献', 'text', ''),
             ('靶点', 'COX-1 / COX-2', '生物活性', 'text', ''),
             ('IC50', '710', '生物活性', 'number', 'nM'),
         ],
         exps=[
             dict(title='水杨酸乙酰化合成阿司匹林', exp_type='合成', operator='李研究员',
                  lab='B203', status='完成', yield_value=78.4,
                  goal='验证乙酰化路线在本实验室条件下的重现性与收率。',
                  materials='水杨酸 2.00 g (14.5 mmol)\n乙酸酐 5.0 mL (53 mmol)\n浓硫酸 3 滴',
                  procedure='1. 50 mL 圆底烧瓶中加入水杨酸与乙酸酐，滴加浓硫酸；\n2. 85°C 水浴搅拌 20 min；\n3. 倒入 40 mL 冰水，析出白色固体；\n4. 抽滤，冷水洗涤，乙醇/水重结晶。',
                  conditions='85 °C，20 min，常压，酸催化',
                  result='得白色针状晶体 2.05 g，熔点 135.2-136.1 °C，HPLC 纯度 99.2%。',
                  conclusion='路线可行，收率 78.4%，重结晶后纯度达标，可放大批产。'),
             dict(title='HPLC 纯度与含量测定', exp_type='表征', operator='王分析',
                  lab='A105', status='完成',
                  goal='建立阿司匹林含量测定的 HPLC 方法并验证批号 ASP-240117。',
                  materials='甲醇（色谱纯）\n0.1% 磷酸水溶液\n阿司匹林对照品',
                  procedure='C18 柱 250×4.6 mm，流动相 甲醇:0.1%磷酸水 = 60:40，流速 1.0 mL/min，检测波长 280 nm。',
                  conditions='25 °C，进样量 20 μL',
                  result='主峰 tR = 4.32 min，面积归一化 99.2%，外标法含量 99.5%。',
                  conclusion='方法学良好（R²=0.9998），该批次合格。'),
             dict(title='加速稳定性考察（40°C/75%RH）', exp_type='测试', operator='李研究员',
                  lab='B203', status='进行中',
                  goal='评估阿司匹林在高湿条件下的水解稳定性。',
                  procedure='将样品置于稳定性试验箱，分别于 0/1/2/4 周取样检测水杨酸含量。',
                  conditions='40 °C，75% RH',
                  result='第 1 周水杨酸 0.12%，第 2 周 0.31%。',
                  conclusion='暂未超标，继续观察至第 4 周。'),
         ]),
    dict(name='水杨酸', iupac_name='2-羟基苯甲酸', formula='C7H6O3',
         smiles='O=C(O)c1ccccc1O', cas='69-72-7', mol_weight=138.12,
         category='原料', owner='李研究员', tags=['原料'],
         description='阿司匹林合成的前体原料。',
         props=[
             ('熔点', '158-159', '理化性质', 'range', '°C'),
             ('外观', '白色针状晶体', '理化性质', 'text', ''),
             ('pKa', '2.97', '理化性质', 'number', ''),
             ('纯度', '99.5', '质量指标', 'number', '%'),
             ('供应商', '阿拉丁', '质量指标', 'text', ''),
             ('储存条件', '避光保存', '安全信息', 'text', ''),
         ],
         exps=[
             dict(title='原料入厂检验', exp_type='测试', operator='王分析', lab='A105',
                  status='完成', goal='确认批次原料纯度符合合成要求。',
                  procedure='熔点测定 + HPLC 归一化法。', conditions='室温',
                  result='熔点 158.4 °C，纯度 99.5%。', conclusion='合格入厂。'),
         ]),
    dict(name='乙酸酐', iupac_name='乙酸酐', formula='C4H6O3',
         smiles='CC(=O)OC(C)=O', cas='108-24-7', mol_weight=102.09,
         category='试剂', owner='李研究员', tags=['酰化试剂'],
         description='乙酰化试剂，易吸湿。',
         props=[
             ('沸点', '139', '理化性质', 'range', '°C'),
             ('密度', '1.08', '理化性质', 'number', 'g/cm³'),
             ('危险性说明', 'H226/H302/H314', '安全信息', 'text', ''),
             ('储存条件', '干燥、通风、远离火源', '安全信息', 'text', ''),
             ('批号', 'AC2O-2312', '质量指标', 'text', ''),
         ],
         exps=[]),
    dict(name='Pd/C 催化剂（5%）', formula='Pd', smiles='[Pd]', cas='7440-05-3',
         mol_weight=106.42, category='催化剂', owner='张博士', tags=['加氢', '催化剂'],
         description='5% 钯碳，用于硝基化合物加氢还原。',
         props=[
             ('外观', '黑色粉末', '理化性质', 'text', ''),
             ('储存条件', '惰性气氛，防潮', '安全信息', 'text', ''),
             ('危险性说明', 'H228（易燃固体）', '安全信息', 'text', ''),
             ('供应商', 'Sigma-Aldrich', '质量指标', 'text', ''),
             ('套用次数', '3', '催化剂性能', 'number', '次'),
             ('TOF', '120', '催化剂性能', 'number', 'h⁻¹'),
         ],
         exps=[
             dict(title='催套用活性评估', exp_type='测试', operator='张博士', lab='C301',
                  status='完成', goal='考察回收 Pd/C 的套用活性衰减。',
                  procedure='同一加氢反应连续套用三次，记录转化率。',
                  conditions='室温，1 atm H2，乙醇溶剂',
                  result='第1次 99%，第2次 94%，第3次 86%。',
                  conclusion='建议套用不超过两次后活化处理。'),
         ]),
    dict(name='对乙酰氨基酚', iupac_name='N-(4-羟基苯基)乙酰胺', formula='C8H9NO2',
         smiles='CC(=O)Nc1ccc(O)cc1', cas='103-90-2', mol_weight=151.16,
         category='小分子', owner='张博士', tags=['解热镇痛'],
         description='与阿司匹林同属解热镇痛类，用于活性对比。',
         props=[
             ('熔点', '169-170', '理化性质', 'range', '°C'),
             ('LogP', '0.46', '理化性质', 'number', ''),
             ('外观', '白色结晶性粉末', '理化性质', 'text', ''),
             ('纯度', '99.8', '质量指标', 'number', '%'),
             ('靶点', 'COX-2 / TRPV1', '生物活性', 'text', ''),
             ('IC50', '4800', '生物活性', 'number', 'nM'),
         ],
         exps=[
             dict(title='体外 COX 抑制活性对比', exp_type='测试', operator='张博士',
                  lab='C301', status='完成', yield_value=None,
                  goal='比较对乙酰氨基酚与阿司匹林的 COX-2 抑制活性。',
                  procedure='使用 COX 抑制剂筛选试剂盒，按说明书操作，设 8 个浓度梯度。',
                  conditions='37 °C，pH 7.4',
                  result='对乙酰氨基酚 IC50 = 4.8 μM；阿司匹林 IC50 = 0.71 μM。',
                  conclusion='体外 COX 抑制阿司匹林更强，但对乙酰氨基酚胃肠道刺激更小。'),
         ]),
    dict(name='布洛芬', formula='C13H18O2', smiles='CC(C)Cc1ccc(cc1)C(C)C(=O)O',
         cas='15687-27-1', mol_weight=206.28, category='小分子', owner='王分析',
         tags=['NSAID'], description='对照品，已在库。',
         props=[
             ('熔点', '75-77', '理化性质', 'range', '°C'),
             ('LogP', '3.97', '理化性质', 'number', ''),
             ('纯度', '99.9', '质量指标', 'number', '%'),
             ('储存条件', '室温密封', '安全信息', 'text', ''),
             ('靶点', 'COX-1 / COX-2', '生物活性', 'text', ''),
         ],
         exps=[]),
]


def main():
    P.init_db()
    conn = P.get_db()
    # 清空（links 为 Task 4 新表、reactions/templates/sources 为方案 B 新表，存在则一并清空）
    for t in ['activity', 'molecule_tags', 'tags', 'relations', 'links', 'properties',
              'experiments', 'molecules', 'reactions', 'templates', 'sources']:
        try:
            conn.execute('DELETE FROM %s' % t)
        except Exception:
            pass
    conn.execute("DELETE FROM sqlite_sequence")
    conn.commit()

    ids = {}
    order = ['阿司匹林', '水杨酸', '乙酸酐', 'Pd/C 催化剂（5%）', '对乙酰氨基酚', '布洛芬']
    name_index = {m['name']: m for m in MOLECULES}

    for i, name in enumerate(order, 1):
        m = name_index[name]
        cur = conn.execute(
            'INSERT INTO molecules(code,name,iupac_name,formula,smiles,inchi,cas,mol_weight,category,description,status,owner,created_at,updated_at)'
            ' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            ('MOL-%04d' % i, m['name'], m.get('iupac_name', ''), m.get('formula', ''),
             m.get('smiles', ''), '', m.get('cas', ''), m.get('mol_weight'),
             m.get('category', '未分类'), m.get('description', ''), 'active',
             m.get('owner', ''), TS, TS))
        mid = cur.lastrowid
        ids[name] = mid
        for t in m.get('tags', []):
            from backend.routes.molecules import _attach_tag
            _attach_tag(conn, mid, t)
        for key, val, grp, dt, unit in m.get('props', []):
            conn.execute(
                'INSERT INTO properties(molecule_id,prop_key,prop_value,group_name,data_type,unit,source,remark,sort_order,created_at,updated_at)'
                ' VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                (mid, key, val, grp, dt, unit, '文献/实测', '', 0, TS, TS))
        for e in m.get('exps', []):
            conn.execute(
                'INSERT INTO experiments(molecule_id,exp_code,title,exp_type,operator,lab,started_at,ended_at,status,goal,materials,procedure,conditions,result,yield_value,conclusion,attachment,created_at,updated_at)'
                ' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (mid, 'EXP-%04d' % (conn.execute('SELECT COUNT(*) c FROM experiments').fetchone()['c'] + 1),
                 e['title'], e.get('exp_type', '合成'), e.get('operator', ''), e.get('lab', ''),
                 '2026-08-20', '2026-08-28', e.get('status', '完成'), e.get('goal', ''),
                 e.get('materials', ''), e.get('procedure', ''), e.get('conditions', ''),
                 e.get('result', ''), e.get('yield_value'), e.get('conclusion', ''), '', TS, TS))
        P.log_activity(conn, 'create', 'molecule', mid, '新增分子 %s' % name)

    relations = [
        ('水杨酸', '阿司匹林', '前体', '乙酰化反应原料'),
        ('乙酸酐', '阿司匹林', '前体', '酰化试剂'),
        ('阿司匹林', '对乙酰氨基酚', '类似物', '同为解热镇痛药'),
        ('阿司匹林', '布洛芬', '类似物', '同属 NSAID'),
        ('Pd/C 催化剂（5%）', '阿司匹林', '催化剂', '路线开发中用于硝基还原'),
    ]
    for a, b, rt, remark in relations:
        conn.execute('INSERT OR IGNORE INTO relations(from_id,to_id,rel_type,remark,created_at) VALUES(?,?,?,?,?)',
                     (ids[a], ids[b], rt, remark, TS))
    conn.commit()
    # relations → links 迁移（Task 4 后图谱/关系读 links 表）
    from backend.core.db import _migrate_relations_to_links
    _migrate_relations_to_links(conn)
    conn.commit()
    conn.close()
    print('seed done: %d molecules' % len(order))


if __name__ == '__main__':
    main()

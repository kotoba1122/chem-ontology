# -*- coding: utf-8 -*-
"""
本体理解评判（Task 8，从 llm_routes.py 拆出）

    POST /api/llm/understand  {requirement} → 结构化评分 JSON，并落库 llm_judgements
"""
import json

from flask import request, g

from app import app, ok, fail
from backend.agent import llm as LLM
from backend.core.db import get_db
from backend.routes.llm_routes import llm_fail

UNDERSTAND_PROMPT = """你是本体建模专家。用户会提出一个自然语言需求，你要判断当前化学本体是否支持该需求，并结构化评分。

【评分 Rubric（各 0-25 分）】
- 类型覆盖：需求涉及的对象类型是否都在本体里
- 字段覆盖：需求涉及的字段是否有 property_def 或可挂载
- 关系覆盖：需求涉及的分子间关系是否在 link_types 里
- 动作覆盖：需求涉及的操作是否已有 action_type 或可组合出来

【输出格式】只输出 JSON，不要任何额外文字：
{
  "supported": "full|partial|none",
  "score": 0-100,
  "rubric": {
    "类型覆盖": {"score": 0-25, "reason": "..."},
    "字段覆盖": {"score": 0-25, "reason": "..."},
    "关系覆盖": {"score": 0-25, "reason": "..."},
    "动作覆盖": {"score": 0-25, "reason": "..."}
  },
  "matched": {"object_types": [...], "link_types": [...], "action_types": [...], "properties": [...]},
  "missing_capabilities": [{"what": "...", "suggest": "..."}],
  "rationale": "一句话总结"
}

【示例 1】需求："找 LogP 在 2-4 之间、能透过血脑屏障的小分子"
输出：{"supported": "partial", "score": 62, "rubric": {"类型覆盖": {"score": 25, "reason": "小分子即 molecule"}, "字段覆盖": {"score": 12, "reason": "LogP 有字典定义，血脑屏障通透性无属性"}, "关系覆盖": {"score": 25, "reason": "不涉及分子间关系"}, "动作覆盖": {"score": 0, "reason": "缺少按属性区间筛选的动作"}}, "matched": {"object_types": ["molecule"], "link_types": [], "action_types": [], "properties": ["LogP"]}, "missing_capabilities": [{"what": "缺少'血脑屏障通透性'属性", "suggest": "新增 property_def: 血脑屏障通透性(bool)"}, {"what": "缺少属性区间筛选", "suggest": "新增 action_type: query-by-property-range"}], "rationale": "对象与属性部分可支撑，缺筛选动作与关键字段"}

【示例 2】需求："把所有 Pd 催化剂按套用次数排序"
输出：{"supported": "partial", "score": 55, "rubric": {"类型覆盖": {"score": 25, "reason": "催化剂是 molecule 的分类"}, "字段覆盖": {"score": 5, "reason": "无'套用次数'属性定义"}, "关系覆盖": {"score": 25, "reason": "不涉及关系"}, "动作覆盖": {"score": 0, "reason": "无排序查询动作"}}, "matched": {"object_types": ["molecule"], "link_types": [], "action_types": [], "properties": []}, "missing_capabilities": [{"what": "缺少'套用次数'属性", "suggest": "新增 property_def: 套用次数(number, 次)"}], "rationale": "需要补属性字典与查询动作"}

【当前本体描述】
%s
"""


def _extract_json(text):
    """从 LLM 输出中提取第一个完整 JSON 对象。"""
    start = (text or '').find('{')
    if start < 0:
        raise ValueError('LLM 输出中未找到 JSON')
    depth = 0
    for i in range(start, len(text)):
        if text[i] == '{':
            depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0:
                return json.loads(text[start:i + 1])
    raise ValueError('LLM 输出的 JSON 不完整')


@app.post('/api/llm/understand')
def llm_understand():
    """本体理解评判：{requirement} → 结构化评分 JSON，并落库 llm_judgements。"""
    body = request.json or {}
    requirement = (body.get('requirement') or '').strip()
    if not requirement:
        return fail('requirement 不能为空')
    conn = get_db(g.project_id)
    try:
        import ontology as ONT
        descriptor = json.dumps(ONT.build_descriptor(conn), ensure_ascii=False, default=str)
        messages = [
            {'role': 'system', 'content': UNDERSTAND_PROMPT % descriptor},
            {'role': 'user', 'content': requirement},
        ]
        resp = LLM.chat(messages, purpose='understand', project_id=g.project_id)
        try:
            result = _extract_json(resp['content'])
        except (ValueError, json.JSONDecodeError) as e:
            return fail('LLM 输出无法解析为 JSON：%s' % e, 502)
        # 落库 llm_judgements
        conn.execute(
            'INSERT INTO llm_judgements(ts,requirement,model,result_json,score,latency_ms)'
            ' VALUES(?,?,?,?,?,?)',
            (LLM._now(), requirement, resp['model'],
             json.dumps(result, ensure_ascii=False), result.get('score'),
             resp['latency_ms']))
        conn.commit()
        return ok(result)
    except Exception as e:
        return llm_fail(e)
    finally:
        conn.close()

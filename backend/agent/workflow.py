# -*- coding: utf-8 -*-
"""
工具流编排（Task 7）：LLM 通过 function calling 自动串行调用 actions / functions。

    run_agent(user_message, project_id, max_steps=8)  非流式，返回 {answer, steps}
    run_agent_events(...)                             生成器版，逐步产出 SSE 事件

每个工具调用步骤写 workflow_runs 表：run_id, step_idx, tool_name, args_json, result_json, ts。
危险动作命中白名单时不执行，返回 requires_confirm + confirm_token，待用户确认后重放。
"""

import datetime
import json
import uuid

import ontology as ONT
from backend.agent import llm as LLM
from backend.core.db import get_db
from backend.agent.tools import build_tools_schema, execute_tool

SYSTEM_PROMPT = """你是化学本体平台的智能助手。你可以调用工具操作用户的分子数据库。
规则：
- 写操作前若参数不明确，先问用户
- 一次最多调用 8 个工具
- 每次调用后观察结果，再决定下一步
- 中文回答
- 反应条件任务优先调用 search-reaction-cases 和 compare-reaction-cases，只有用户要求保存时才调用 save-comparison。
- AREA 不是收率；AMBIENT 不能补成 25°C；结构相似度不是反应成功概率。
- 比较结论须带证据引用和不可比原因；未经用户真实审核，不得代签语义审核。
"""


def _now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _compact_descriptor(conn):
    """精简版本体描述（只列 id + label + 参数名），塞进 system prompt。"""
    onto = ONT.load_ontology(conn)
    lines = ['当前本体可用工具：',
             '- 内置查询 search-molecules（搜索分子）参数：q,limit',
             '- 内置查询 get-molecule-detail（分子详情+属性）参数：molecule_id',
             '- 内置查询 search-reactions（按专利/来源/年份/收率搜反应）参数：'
             'q,patent_id,source,year,year_from,year_to,yield_min,limit']
    for a in onto['action_types']:
        params = ','.join(p['name'] for p in (a.get('params') or []))
        lines.append('- 动作 %s（%s）参数：%s' % (a['id'], a.get('label') or '', params))
    for f in onto['functions']:
        params = ','.join(p['name'] for p in (f.get('params') or []))
        lines.append('- 函数 %s（%s）参数：%s' % (f['id'], f.get('label') or '', params))
    return '\n'.join(lines)


def _write_run(conn, run_id, step_idx, tool_name, args, result):
    try:
        conn.execute(
            'INSERT INTO workflow_runs(run_id,step_idx,tool_name,args_json,result_json,ts)'
            ' VALUES(?,?,?,?,?,?)',
            (run_id, step_idx, tool_name,
             json.dumps(args, ensure_ascii=False),
             json.dumps(result, ensure_ascii=False, default=str), _now()))
        conn.commit()
    except Exception:
        pass


def run_agent_events(user_message, project_id, max_steps=8, model=None, confirm=None):
    """
    生成器：逐步产出事件 dict（event: step / requires_confirm / done / error）。
    confirm={'action','args','confirm_token'} 时直接执行已确认的危险动作。
    """
    conn = get_db(project_id)
    run_id = uuid.uuid4().hex[:12]
    steps = []
    try:
        # 用户已确认危险动作：直接执行后收尾
        if confirm:
            result = execute_tool(confirm['action'], confirm.get('args'), conn,
                                  confirm_token=confirm.get('confirm_token'))
            steps.append({'tool': confirm['action'], 'args': confirm.get('args'),
                          'result': result})
            _write_run(conn, run_id, 0, confirm['action'], confirm.get('args'), result)
            yield {'event': 'step', 'data': steps[-1]}
            answer = '已执行确认的动作 %s。%s' % (
                confirm['action'], result.get('error') or '执行成功。')
            yield {'event': 'done', 'data': {'answer': answer, 'steps': steps,
                                             'run_id': run_id}}
            return

        tools = build_tools_schema(conn)
        messages = [
            {'role': 'system', 'content': SYSTEM_PROMPT + '\n' + _compact_descriptor(conn)},
            {'role': 'user', 'content': user_message},
        ]
        for step_idx in range(max_steps):
            resp = LLM.chat(messages, tools=tools, purpose='agent',
                            project_id=project_id, model=model)
            if resp['tool_calls']:
                # 追加 assistant 消息（含 tool_calls），再逐个执行工具
                messages.append({
                    'role': 'assistant',
                    'content': resp['content'] or '',
                    'tool_calls': [{
                        'id': tc['id'], 'type': 'function',
                        'function': {'name': tc['name'], 'arguments': json.dumps(tc['args'], ensure_ascii=False)},
                    } for tc in resp['tool_calls']],
                })
                if resp.get('_provider_reasoning'):
                    messages[-1]['reasoning_content']=resp['_provider_reasoning']
                for tc in resp['tool_calls']:
                    result = execute_tool(tc['name'], tc['args'], conn)
                    _write_run(conn, run_id, step_idx, tc['name'], tc['args'], result)
                    step = {'tool': tc['name'], 'args': tc['args'], 'result': result}
                    steps.append(step)
                    # 危险动作：中断流程，等待用户确认
                    if result.get('requires_confirm'):
                        yield {'event': 'requires_confirm', 'data': {
                            'requires_confirm': True,
                            'action': result['action'],
                            'args': result['args'],
                            'confirm_token': result['confirm_token'],
                            'steps': steps,
                            'run_id': run_id,
                        }}
                        return
                    yield {'event': 'step', 'data': step}
                    messages.append({
                        'role': 'tool', 'tool_call_id': tc['id'],
                        'content': json.dumps(result, ensure_ascii=False, default=str),
                    })
                continue
            # 无工具调用 → 输出最终回答
            yield {'event': 'done', 'data': {'answer': resp['content'], 'steps': steps,
                                             'run_id': run_id}}
            return
        yield {'event': 'done', 'data': {'answer': '已达最大步数（%d），请缩小任务范围后重试。' % max_steps,
                                         'steps': steps, 'run_id': run_id}}
    except LLM.LLMNotConfigured:
        raise  # 未配置 key 直接上抛，路由层映射 503
    except Exception as e:
        yield {'event': 'error', 'data': {'error': str(e), 'steps': steps, 'run_id': run_id}}
    finally:
        conn.close()


def run_agent(user_message, project_id, max_steps=8, model=None, confirm=None):
    """非流式入口：消费事件流，返回最终结果 dict。"""
    final = {'answer': '', 'steps': []}
    for ev in run_agent_events(user_message, project_id, max_steps, model, confirm):
        if ev['event'] in ('done', 'requires_confirm', 'error'):
            final = ev['data']
    return final

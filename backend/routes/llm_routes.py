# -*- coding: utf-8 -*-
"""
LLM 路由（Task 6；Task 7/8 的 agent / understand 接口也在本模块扩展）

    POST /api/llm/chat          {messages, tools?}   非流式
    POST /api/llm/chat/stream   {messages}           SSE（text/event-stream）
    GET  /api/llm/logs?limit=50                      调用审计
    GET  /api/llm/config                             model / base_url 前缀 / 是否配置 key（不返回 key）

异常映射：无 key → 503；超时 → 504；429 透传；网络异常 → 502。
"""

import json

from flask import request, Response, g, stream_with_context

from app import app, ok, fail, rows_to_list
from backend.agent import llm as LLM
from backend.core.db import get_db


def llm_fail(e):
    """统一把 LLM 异常映射为 HTTP 错误响应。"""
    if isinstance(e, LLM.LLMNotConfigured):
        return fail('请在 .env 配置 DASHSCOPE_API_KEY', 503)
    try:
        import openai
        if isinstance(e, openai.APITimeoutError):
            return fail('LLM 请求超时', 504)
        if isinstance(e, openai.RateLimitError):
            return fail('LLM 限流，请稍后重试', 429)
        if isinstance(e, openai.APIConnectionError):
            return fail('LLM 网络异常：%s' % e, 502)
        if isinstance(e, openai.APIStatusError):
            return fail('LLM 服务错误：%s' % getattr(e, 'message', str(e)), e.status_code or 502)
    except ImportError:
        pass
    return fail('LLM 调用失败：%s' % e, 502)


@app.post('/api/llm/chat')
def llm_chat():
    body = request.json or {}
    messages = body.get('messages') or []
    if not messages:
        return fail('messages 不能为空')
    try:
        result = LLM.chat(messages, tools=body.get('tools'),
                          purpose='chat', project_id=g.project_id)
    except Exception as e:
        return llm_fail(e)
    result.pop('_provider_reasoning',None)
    return ok(result)


@app.post('/api/llm/chat/stream')
def llm_chat_stream():
    body = request.json or {}
    messages = body.get('messages') or []
    if not messages:
        return fail('messages 不能为空')
    try:
        gen = LLM.chat_stream(messages, purpose='chat', project_id=g.project_id)
    except Exception as e:
        return llm_fail(e)

    @stream_with_context
    def event_stream():
        try:
            for token in gen:
                yield 'data: %s\n\n' % json.dumps({'token': token}, ensure_ascii=False)
        except Exception as e:
            # 流式中途出错：以 SSE 事件通知前端
            yield 'event: error\ndata: %s\n\n' % json.dumps({'error': str(e)}, ensure_ascii=False)
        yield 'data: [DONE]\n\n'

    return Response(event_stream(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@app.get('/api/llm/logs')
def llm_logs():
    limit = min(200, max(1, int(request.args.get('limit', 50))))
    conn = get_db(g.project_id)
    data = rows_to_list(conn.execute(
        'SELECT * FROM llm_logs ORDER BY id DESC LIMIT ?', (limit,)))
    conn.close()
    return ok(data)


@app.get('/api/llm/config')
def llm_config():
    cfg = LLM.get_config()
    return ok({
        'model': cfg['model'],
        'base_url_prefix': cfg['base_url'][:40],  # 只回前缀，不暴露完整配置
        'configured': LLM.is_configured(),
    })


# ============================================================
# 工具流 Agent（Task 7）
# ============================================================
@app.post('/api/llm/agent')
def llm_agent():
    """非流式 Agent：{message} → {answer, steps}；危险动作返回 requires_confirm。"""
    body = request.json or {}
    message = (body.get('message') or '').strip()
    if not message and not body.get('confirm'):
        return fail('message 不能为空')
    try:
        from backend.agent import workflow as WF
        result = WF.run_agent(message, g.project_id,
                              max_steps=int(body.get('max_steps') or 8),
                              confirm=body.get('confirm'))
    except Exception as e:
        return llm_fail(e)
    if 'error' in result and 'answer' not in result:
        return fail(result['error'], 502)
    return ok(result)


@app.post('/api/llm/agent/stream')
def llm_agent_stream():
    """流式 Agent：SSE 事件 step / requires_confirm / done / error。"""
    body = request.json or {}
    message = (body.get('message') or '').strip()
    if not message and not body.get('confirm'):
        return fail('message 不能为空')

    @stream_with_context
    def event_stream():
        try:
            from backend.agent import workflow as WF
            for ev in WF.run_agent_events(message, g.project_id,
                                          max_steps=int(body.get('max_steps') or 8),
                                          confirm=body.get('confirm')):
                yield 'event: %s\ndata: %s\n\n' % (
                    ev['event'], json.dumps(ev['data'], ensure_ascii=False, default=str))
        except Exception as e:
            yield 'event: error\ndata: %s\n\n' % json.dumps({'error': str(e)}, ensure_ascii=False)

    return Response(event_stream(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@app.get('/api/llm/agent/runs')
def llm_agent_runs():
    """工具流历史：按 run_id 分组返回最近的 run。"""
    limit = min(100, max(1, int(request.args.get('limit', 20))))
    conn = get_db(g.project_id)
    rows = rows_to_list(conn.execute(
        'SELECT * FROM workflow_runs ORDER BY id DESC LIMIT ?', (limit * 10,)))
    conn.close()
    runs = {}
    for r in rows:
        run = runs.setdefault(r['run_id'], {'run_id': r['run_id'], 'ts': r['ts'], 'steps': []})
        run['steps'].append(r)
    return ok(list(runs.values())[:limit])

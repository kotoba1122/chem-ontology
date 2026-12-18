# -*- coding: utf-8 -*-
"""
LLM 接入层（Task 6）：DashScope OpenAI 兼容模式。

    get_client()                        构造 openai.OpenAI 客户端（配置从 .env 读）
    chat(messages, tools, purpose)      非流式调用，支持 function calling
    chat_stream(messages, purpose)      流式调用，逐 token yield

每次调用写 llm_logs 表：ts, model, messages_json, response_json, tool_calls_json,
prompt_tokens, completion_tokens, latency_ms, purpose。
"""
import json
import os
import time

# .env 里的占位 key 视为未配置
_PLACEHOLDER = 'sk-在这里填你的key'


class LLMNotConfigured(Exception):
    """未配置 DASHSCOPE_API_KEY 时抛出，路由层映射为 503。"""


def get_config():
    """当前 LLM 配置（不暴露 key 本体）。"""
    return {
        'api_key': os.environ.get('LLM_API_KEY') or os.environ.get('DEEPSEEK_API_KEY') or os.environ.get('DASHSCOPE_API_KEY', ''),
        'base_url': os.environ.get('LLM_BASE_URL', 'https://api.deepseek.com' if os.environ.get('DEEPSEEK_API_KEY') else 'https://dashscope.aliyuncs.com/compatible-mode/v1'),
        'model': os.environ.get('LLM_MODEL', 'deepseek-flash' if os.environ.get('DEEPSEEK_API_KEY') else 'qwen-plus'),
        'timeout': float(os.environ.get('LLM_TIMEOUT', '60')),
        'max_tokens': int(os.environ.get('LLM_MAX_TOKENS', '2048')),
        'thinking': os.environ.get('LLM_THINKING','enabled'),
        'reasoning_effort': os.environ.get('LLM_REASONING_EFFORT','high'),
    }


def is_configured():
    key = get_config()['api_key']
    return bool(key) and key != _PLACEHOLDER


def get_client():
    if not is_configured():
        raise LLMNotConfigured('请在 .env 配置 LLM_API_KEY 或 DEEPSEEK_API_KEY')
    from openai import OpenAI
    cfg = get_config()
    return OpenAI(base_url=cfg['base_url'], api_key=cfg['api_key'], timeout=cfg['timeout'])


def _write_log(project_id, record):
    """写 llm_logs；日志失败不影响主流程。"""
    try:
        from backend.core.db import get_db
        conn = get_db(project_id)
        conn.execute(
            'INSERT INTO llm_logs(ts,model,messages_json,response_json,tool_calls_json,'
            'prompt_tokens,completion_tokens,latency_ms,purpose) VALUES(?,?,?,?,?,?,?,?,?)',
            (record.get('ts'), record.get('model'), record.get('messages_json'),
             record.get('response_json'), record.get('tool_calls_json'),
             record.get('prompt_tokens'), record.get('completion_tokens'),
             record.get('latency_ms'), record.get('purpose')))
        conn.commit()
        conn.close()
    except Exception:
        pass


def _now():
    import datetime
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

def _log_messages(messages):
    # Provider continuation metadata is transient, not a user-visible audit field.
    return json.dumps([{k:v for k,v in m.items() if k!='reasoning_content'} for m in messages],ensure_ascii=False)


def chat(messages, tools=None, stream=False, purpose='chat', project_id=None, model=None):
    """
    非流式调用。返回归一化 dict：
        {'content': str, 'tool_calls': [{'id','name','args'}],
         'model': str, 'usage': {...}, 'latency_ms': int}
    """
    client = get_client()
    cfg = get_config()
    kwargs = {'model': model or cfg['model'], 'messages': messages,
              'max_tokens': cfg['max_tokens']}
    if tools:
        kwargs['tools'] = tools
    if 'api.deepseek.com' in cfg['base_url']:
        kwargs.update(reasoning_effort=cfg['reasoning_effort'],extra_body={'thinking':{'type':cfg['thinking']}})
    t0 = time.time()
    resp = client.chat.completions.create(**kwargs)
    latency_ms = int((time.time() - t0) * 1000)
    msg = resp.choices[0].message
    tool_calls = [{
        'id': tc.id, 'name': tc.function.name,
        'args': json.loads(tc.function.arguments or '{}'),
    } for tc in (msg.tool_calls or [])]
    usage = {
        'prompt_tokens': getattr(resp.usage, 'prompt_tokens', None),
        'completion_tokens': getattr(resp.usage, 'completion_tokens', None),
    }
    _write_log(project_id, {
        'ts': _now(), 'model': resp.model, 'purpose': purpose,
        'messages_json': _log_messages(messages),
        'response_json': json.dumps({'content': msg.content or ''}, ensure_ascii=False),
        'tool_calls_json': json.dumps(tool_calls, ensure_ascii=False),
        'prompt_tokens': usage['prompt_tokens'],
        'completion_tokens': usage['completion_tokens'],
        'latency_ms': latency_ms,
    })
    return {'content': msg.content or '', 'tool_calls': tool_calls,
            'model': resp.model, 'usage': usage, 'latency_ms': latency_ms,
            '_provider_reasoning':getattr(msg,'reasoning_content',None)}


def chat_stream(messages, purpose='chat', project_id=None, model=None):
    """流式调用：逐 token yield 文本；流结束后写 llm_logs。"""
    client = get_client()
    cfg = get_config()
    t0 = time.time()
    extra={}
    if 'api.deepseek.com' in cfg['base_url']:
        extra={'reasoning_effort':cfg['reasoning_effort'],'extra_body':{'thinking':{'type':cfg['thinking']}}}
    stream = client.chat.completions.create(
        model=model or cfg['model'], messages=messages,
        max_tokens=cfg['max_tokens'], stream=True,
        stream_options={'include_usage': True},**extra)
    collected = []
    usage = {}
    for chunk in stream:
        if chunk.choices:
            delta = chunk.choices[0].delta.content
            if delta:
                collected.append(delta)
                yield delta
        if getattr(chunk, 'usage', None):
            usage = {
                'prompt_tokens': getattr(chunk.usage, 'prompt_tokens', None),
                'completion_tokens': getattr(chunk.usage, 'completion_tokens', None),
            }
    _write_log(project_id, {
        'ts': _now(), 'model': model or cfg['model'], 'purpose': purpose,
        'messages_json': _log_messages(messages),
        'response_json': json.dumps({'content': ''.join(collected)}, ensure_ascii=False),
        'tool_calls_json': '[]',
        'prompt_tokens': usage.get('prompt_tokens'),
        'completion_tokens': usage.get('completion_tokens'),
        'latency_ms': int((time.time() - t0) * 1000),
    })

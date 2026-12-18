"""Bounded live check. Credentials come only from .env/environment; never print them."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
from backend.agent import llm

def main():
    try:
        result=llm.chat([{'role':'user','content':'只回复：连接成功'}],purpose='connection_check')
        print({'connection_ok':bool(result['content']),'model':result['model'],'usage':result['usage']})
        from backend.agent.workflow import run_agent
        result=run_agent('请使用 search-reaction-cases 查询 C–N coupling 的 2 条反应案例，简短说明数据仍待审核，不保存或修改数据。','reaction-pilot',max_steps=4)
        success=bool(result.get('answer')) and not result.get('error') and '已达最大步数' not in result.get('answer','') and bool(result.get('steps')) and all(s['result'].get('ok') for s in result['steps'])
        print({'agent_ok':success,'tools':[s['tool'] for s in result.get('steps',[])],
               'error':result.get('error'),'answer':result.get('answer','')[:300]})
        if not success: raise SystemExit(1)
    except Exception as exc:
        print({'connection_ok':False,'error_type':type(exc).__name__,'status':getattr(exc,'status_code',None)})
        raise SystemExit(1)

if __name__=='__main__': main()

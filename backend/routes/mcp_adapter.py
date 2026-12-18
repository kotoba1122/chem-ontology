"""Stateless MCP JSON-RPC adapter sharing the same contracts and execution service.

This is a minimal Streamable HTTP JSON response transport, not a stdio server.
Sessions, subscriptions and server-initiated requests are deliberately unsupported.
"""
import json
from flask import request,g,jsonify,Response
from app import app
from backend.core.db import get_db
# 给 ai 用的 mcp 工具合集
@app.post('/mcp')
def mcp():
    from app import WRITE_TOKEN
    if WRITE_TOKEN and request.headers.get('X-API-Token')!=WRITE_TOKEN:
        return jsonify(error='Unauthorized'),401
    body=request.get_json(silent=True)
    if not isinstance(body,dict): return jsonify(jsonrpc='2.0',id=None,error={'code':-32600,'message':'Invalid Request'}),400
    rid=body.get('id'); method=body.get('method'); params=body.get('params') or {}
    if 'id' not in body: return Response(status=202)
    conn=get_db(g.project_id)
    try:
        if method=='initialize':
            result={'protocolVersion':'2025-06-18','capabilities':{'tools':{'listChanged':False}},
                    'serverInfo':{'name':'chem-ontology','version':'3.0.0'}}
        elif method=='ping': result={}
        elif method=='tools/list':
            from backend.ontology.loader import load_ontology
            from backend.ontology.contracts import input_schema
            onto=load_ontology(conn)
            # Expose read functions only: external writes use authenticated Action APIs.
            result={'tools':[{'name':f['id'],'title':f.get('label',f['id']),
                              'description':f.get('description',''),'inputSchema':input_schema(f),
                              'outputSchema':f.get('output_schema',{'type':'object'}),
                              'annotations':{'readOnlyHint':True}} for f in onto['functions']]}
        elif method=='tools/call':
            from backend.routes.legacy_ontology import run_function_core
            try:
                output=run_function_core(params['name'],params.get('arguments') or {},conn)
                result={'content':[{'type':'text','text':json.dumps(output,ensure_ascii=False)}],
                        'structuredContent':output,'isError':False}
            except Exception as exc:
                result={'content':[{'type':'text','text':str(exc)}],'isError':True}
        else:
            return jsonify(jsonrpc='2.0',id=rid,error={'code':-32601,'message':'Method not found'})
        return jsonify(jsonrpc='2.0',id=rid,result=result)
    finally: conn.close()

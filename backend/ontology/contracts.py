"""One schema contract for HTTP, generated forms, Agent and MCP tools."""
def input_schema(spec):
    if spec.get('input_schema'): return spec['input_schema']
    properties={}
    required=[]
    for p in spec.get('params',[]):
        kind=p.get('type','string')
        typ={'number':'number','integer':'integer','boolean':'boolean','list':'array','json':'object',
             'enum':'string'}.get(kind,'integer' if kind.startswith('object:') else 'string')
        prop={'type':typ,'description':p.get('label') or p['name']}
        if typ=='array': prop['items']={'type':p.get('items_type','string')}
        if p.get('enum'): prop['enum']=p['enum']
        for key in ['minimum','maximum','minItems','maxItems','minLength']:
            if key in p: prop[key]=p[key]
        properties[p['name']]=prop
        if p.get('required'): required.append(p['name'])
    return {'type':'object','properties':properties,'required':required}

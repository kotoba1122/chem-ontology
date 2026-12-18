"""Integration invariants for the semantic workspace; isolated DBs, no live LLM."""
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TEST_DATA=tempfile.mkdtemp(prefix='chem-semantic-tests-')
os.environ['CHEM_DATA_DIR']=TEST_DATA
for key in ['LLM_API_KEY','DEEPSEEK_API_KEY','DASHSCOPE_API_KEY']: os.environ[key]=''

import app as application
from backend.core.db import get_db
from backend.domain.reaction_workspace import import_pilot
from backend.domain.semantic import create_object, get_object

class SemanticWorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        application.init_db()
        cls.client=application.app.test_client()
        with get_db() as conn:
            result=import_pilot(conn)
            assert result['imported']==1058
        with get_db() as conn:
            cls.cn=[r[0] for r in conn.execute("SELECT id FROM reaction_cases WHERE yield_kind LIKE 'YIELD:%' AND family='C–N coupling' LIMIT 2")]
            cls.area=[r[0] for r in conn.execute("SELECT id FROM reaction_cases WHERE yield_kind LIKE 'AREA:%' LIMIT 2")]

    def post(self,url,data,headers=None):
        r=self.client.post(url,json=data,headers=headers)
        self.assertTrue(r.is_json,(r.status_code,r.data[:200]))
        return r

    def test_01_pilot_and_idempotency(self):
        with get_db() as conn:
            before=conn.execute('SELECT COUNT(*) FROM semantic_objects').fetchone()[0]
            self.assertEqual(import_pilot(conn)['skipped'],1058)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM semantic_objects').fetchone()[0],before)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM reaction_cases WHERE family='Suzuki' AND yield_value=0").fetchone()[0],140)

    def test_02_area_never_satisfies_yield_filter(self):
        data=self.client.get('/api/reaction-cases/search?yield_min=0&page_size=100').get_json()['data']
        self.assertTrue(data['items'])
        self.assertTrue(all(x['yield_kind'].startswith('YIELD:') for x in data['items']))
        self.assertEqual(self.post('/api/comparisons/preview',{'case_ids':self.area}).get_json()['data']['comparability'],'not_comparable')
        with get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM reaction_cases WHERE yield_kind LIKE 'AREA:%' AND temperature_c IS NULL").fetchone()[0],288)

    def test_03_search_structure_and_invalid_values(self):
        r=self.client.get('/api/reaction-cases/search?smiles=c1ccccc1&page_size=3')
        self.assertEqual(r.status_code,200)
        self.assertTrue(all('similarity' in x for x in r.get_json()['data']['items']))
        self.assertEqual(self.client.get('/api/reaction-cases/search?smiles=notasmiles').status_code,422)
        self.assertEqual(self.client.get('/api/reaction-cases/search?temperature_max=NaN').status_code,422)

    def test_04_save_idempotency_and_review_staleness(self):
        args={'case_ids':self.cn,'request_key':'test-save','query':{'family':'C–N coupling'}}
        first=self.post('/api/comparisons',args).get_json()['data']
        self.assertEqual(self.post('/api/comparisons',args).get_json()['data'],first)
        self.assertEqual(self.post('/api/comparisons',{**args,'query':{'q':'different'}}).status_code,422)
        cid=first['comparison_id']
        self.assertFalse(self.client.get(f'/api/semantic/objects/{cid}').get_json()['data']['stale'])
        obj=self.client.get(f'/api/semantic/objects/{self.cn[0]}').get_json()['data']
        review={'object_id':obj['id'],'object_revision':obj['revision'],'decision':'approved','reviewer':'测试审核员','reason':'已核对源记录口径'}
        self.assertEqual(self.post('/api/reviews',review).status_code,200)
        self.assertTrue(self.client.get(f'/api/semantic/objects/{cid}').get_json()['data']['stale'])
        self.assertEqual(self.post('/api/reviews',review).status_code,422)

    def test_05_documents_evidence_and_no_evidence_answer(self):
        body={'format':'text','name':'实验补充材料','source_ref':'test:SI','content':'Catalyst screening: temperature 80 C; isolated yield 82%.\f乙醇作为溶剂，反应时间为两小时。'}
        first=self.post('/api/documents',body)
        self.assertEqual(first.status_code,200,first.get_json())
        self.assertEqual(first.get_json()['data']['pages'],2)
        self.assertTrue(self.post('/api/documents',body).get_json()['data']['duplicated'])
        for q in ['Catalyst','乙醇']:
            rows=self.client.get('/api/evidence/search',query_string={'q':q}).get_json()['data']['items']
            self.assertTrue(rows)
            self.assertTrue(rows[0]['evidence_id'])
        r=self.post('/api/research/answer',{'q':'no_such_source_xyz','generate':True}).get_json()['data']
        self.assertEqual(r['evidence_ids'],[])

    def test_06_event_replay_and_payload_conflict(self):
        with get_db() as conn:
            evidence=conn.execute('SELECT evidence_id FROM reaction_cases WHERE id=?',(self.cn[0],)).fetchone()[0]
        body={'event_id':'eln-test-1','event_type':'ExperimentCompleted','payload':{'case_id':self.cn[0],'kind':'YIELD','value':0,'unit':'%','evidence_id':evidence}}
        first=self.post('/api/events',body)
        self.assertEqual(first.status_code,200,first.get_json())
        self.assertTrue(self.post('/api/events',body).get_json()['data']['duplicated'])
        body['payload']['value']=1
        self.assertEqual(self.post('/api/events',body).status_code,422)

    def test_07_custom_type_and_contract(self):
        r=self.post('/api/admin/object-types',{'id':'custom-assay','label':'测试项目', 'table_name':'semantic_objects',
           'semantic':{'definition':'明确边界的检测记录','aliases':['assay'],'input_schema':{'type':'object','required':['score'],'properties':{'score':{'type':'number','minimum':0,'maximum':1}}}}})
        self.assertEqual(r.status_code,200,r.get_json())
        self.assertEqual(self.post('/api/semantic/objects',{'type_id':'custom-assay','payload':{'score':2}}).status_code,422)
        self.assertEqual(self.post('/api/semantic/objects',{'type_id':'custom-assay','payload':{'score':0.5}}).status_code,200)
        self.assertEqual(self.post('/api/admin/functions',{'id':'bad-meta','semantic':{'handler':{'type':'sql'}}}).status_code,422)

    def test_08_function_alias_and_readonly_contract(self):
        self.assertEqual(self.post('/api/admin/functions',{'id':'alias-smiles','params':[{'name':'smiles','type':'string','required':True}],
                         'handler':{'type':'builtin','name':'validate-smiles'},'semantic':{'output_schema':{'type':'object','required':['valid']}}}).status_code,200)
        self.assertTrue(self.post('/api/functions/alias-smiles',{'smiles':'CCO'}).get_json()['data']['valid'])
        self.assertEqual(self.post('/api/functions/alias-smiles',{}).status_code,422)
        self.assertEqual(self.post('/api/admin/functions',{'id':'write-function','handler':{'type':'sql','template':"UPDATE molecules SET owner='bad'"}}).status_code,422)

    def test_09_output_validation_rolls_back_action(self):
        molecule=self.post('/api/molecules',{'name':'输出校验测试'}).get_json()['data']['id']
        action={'id':'bad-output-action','target_type':'molecule', 'params':[{'name':'mid','type':'integer','required':True}],
                'handler':{'type':'sql','template':"UPDATE molecules SET owner='should rollback' WHERE id=?",'params':['mid']},
                'semantic':{'output_schema':{'type':'object','required':['nonexistent']}}}
        self.assertEqual(self.post('/api/admin/action-types',action).status_code,200)
        self.assertEqual(self.post('/api/actions/bad-output-action/execute',{'mid':molecule}).status_code,422)
        owner=self.client.get(f'/api/molecules/{molecule}').get_json()['data']['owner']
        self.assertNotEqual(owner,'should rollback')

    def test_10_unknown_link_and_delete_cleanup(self):
        a=self.post('/api/molecules',{'name':'关系 A'}).get_json()['data']['id']
        b=self.post('/api/molecules',{'name':'关系 B'}).get_json()['data']['id']
        self.assertEqual(self.post('/api/relations',{'from_id':a,'to_id':b,'link_type_id':'unknown-relation'}).status_code,422)
        self.assertEqual(self.post('/api/relations',{'from_id':a,'to_id':b,'link_type_id':'has_product'}).status_code,422)
        self.assertEqual(self.post('/api/relations',{'from_id':a,'to_id':b,'rel_type':'类似物'}).status_code,200)
        self.client.delete(f'/api/molecules/{a}')
        with get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM links WHERE from_kind='molecule' AND from_id=?",(a,)).fetchone()[0],0)

    def test_11_import_savepoint_restores_caches(self):
        from backend.importers import reaction_import as ri
        real=ri.get_or_create_molecule
        calls=0
        def injected(*a,**kw):
            nonlocal calls
            result=real(*a,**kw); calls+=1
            if calls==1: raise ValueError('injected row failure after insert')
            return result
        row={'reaction_hash':'atomic-test','reactants':'CCO','products':'CC=O','source':'test-source','ID':'test-case'}
        with get_db() as conn,patch.object(ri,'get_or_create_molecule',side_effect=injected):
            result=ri.commit_reaction_rows(conn,[row,row])
            self.assertEqual(result['reactions_new'],1)
            self.assertEqual(len(result['errors']),1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM reactions WHERE reaction_hash='atomic-test'").fetchone()[0],1)
            self.assertEqual(ri.commit_reaction_rows(conn,[{}])['reactions_new'],0)

    def test_12_mcp_shared_output_contract(self):
        listed=self.post('/mcp',{'jsonrpc':'2.0','id':1,'method':'tools/list'}).get_json()['result']['tools']
        self.assertTrue(any(t['name']=='compare-reaction-cases' and t.get('outputSchema') for t in listed))
        self.assertFalse(any(t['name']=='review-semantic-object' for t in listed))
        called=self.post('/mcp',{'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':'compare-reaction-cases','arguments':{'case_ids':self.cn}}}).get_json()['result']
        self.assertFalse(called['isError'])
        self.assertIn('comparability',called['structuredContent'])

    def test_13_snapshot_preserves_graph(self):
        exported=self.client.get('/api/export').get_json()
        self.assertEqual(exported['snapshot_format'],'chem-ontology-3')
        self.assertTrue(exported['tables']['links'])
        self.assertEqual(self.post('/api/projects',{'id':'restore-test','name':'恢复测试'}).status_code,200)
        restored=self.post('/api/import',exported,{'X-Project-Id':'restore-test'})
        self.assertEqual(restored.status_code,200,restored.get_json())
        with get_db('restore-test') as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM links').fetchone()[0],len(exported['tables']['links']))
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM reaction_cases').fetchone()[0],1058)
        self.assertEqual(self.post('/api/import',exported,{'X-Project-Id':'restore-test'}).status_code,422)

    def test_14_migration_old_database_keeps_ids(self):
        old=Path(TEST_DATA)/'legacy.db'
        with sqlite3.connect(Path(__file__).resolve().parents[1]/'chem_ontology.db') as source,sqlite3.connect(old) as target:
            source.backup(target)
        conn=sqlite3.connect(old); conn.row_factory=sqlite3.Row
        before=[tuple(r) for r in conn.execute('SELECT id,code FROM molecules ORDER BY id')]
        from backend.core.migrate_kb import migrate_kb_conn
        migrate_kb_conn(conn); migrate_kb_conn(conn)
        self.assertEqual(before,[tuple(r) for r in conn.execute('SELECT id,code FROM molecules ORDER BY id')])
        self.assertEqual(conn.execute('SELECT MAX(version) FROM schema_version').fetchone()[0],3)
        conn.close()

    def test_15_deepseek_arguments_without_network(self):
        from backend.agent import llm
        from types import SimpleNamespace as NS
        fake=NS(choices=[NS(message=NS(content='ok',tool_calls=[],reasoning_content='provider continuation'))],usage=NS(prompt_tokens=1,completion_tokens=1),model='deepseek-flash')
        with patch.dict(os.environ,{'DEEPSEEK_API_KEY':'test-key','LLM_BASE_URL':'https://api.deepseek.com','LLM_MODEL':'deepseek-flash'}),patch.object(llm,'get_client') as client:
            client.return_value.chat.completions.create.return_value=fake
            result=llm.chat([{'role':'user','content':'test'}])
            kwargs=client.return_value.chat.completions.create.call_args.kwargs
            self.assertEqual(kwargs['extra_body']['thinking']['type'],'enabled')
            self.assertEqual(kwargs['reasoning_effort'],'high')
            self.assertEqual(result['content'],'ok')

    def test_16_preconditions_and_generic_result_mapping(self):
        a=self.post('/api/molecules',{'name':'前置条件样本','status':'archived'}).get_json()['data']['id']
        action={'id':'guarded-mapping','target_type':'custom-assay','params':[{'name':'mid','type':'integer','required':True}],
                'handler':{'type':'sql','template':'SELECT 1'},'semantic':{
                    'preconditions':[{'kind':'field_equals','type_id':'molecule','param':'mid','field':'status','value':'active'}],
                    'result_mapping':{'type_id':'custom-assay','label':'映射结果','fields':{'score':{'literal':0.5}}}}}
        self.assertEqual(self.post('/api/admin/action-types',action).status_code,200)
        self.assertEqual(self.post('/api/actions/guarded-mapping/execute',{'mid':a}).status_code,422)
        self.client.put(f'/api/molecules/{a}',json={'status':'active'})
        r=self.post('/api/actions/guarded-mapping/execute',{'mid':a})
        self.assertEqual(r.status_code,200,r.get_json())
        with get_db() as conn:
            self.assertTrue(conn.execute("SELECT 1 FROM links WHERE from_kind='custom-assay' AND to_kind='action_run' AND link_type_id='generated_by'").fetchone())
            self.assertTrue(conn.execute("SELECT 1 FROM semantic_objects WHERE type_id='action_run' AND json_extract(payload_json,'$.status')='failed'").fetchone())

    def test_17_generic_update_revision_history(self):
        obj=self.post('/api/semantic/objects',{'type_id':'custom-assay','payload':{'score':0.2}}).get_json()['data']['id']
        r=self.client.put(f'/api/semantic/objects/{obj}',json={'revision':1,'payload':{'score':0.3}})
        self.assertEqual(r.status_code,200,r.get_json())
        self.assertEqual(r.get_json()['data']['revision'],2)
        self.assertEqual(self.client.put(f'/api/semantic/objects/{obj}',json={'revision':1,'payload':{'score':0.4}}).status_code,422)
        self.assertEqual(len(self.client.get(f'/api/semantic/objects/{obj}/history').get_json()['data']),1)

    def test_18_family_alias_and_immutable_release(self):
        for q in ['C-N coupling','C–N coupling','C-N偶联']:
            self.assertEqual(self.client.get('/api/reaction-cases/search',query_string={'q':q}).get_json()['data']['total'],552)
        self.assertEqual(self.post('/api/ontology/releases',{'id':'test-release'}).status_code,200)
        self.client.put('/api/admin/object-types/custom-assay',json={'label':'新的名称'})
        self.assertEqual(self.post('/api/ontology/releases',{'id':'test-release'}).status_code,422)

    def test_19_admin_semantic_roundtrip_and_guards(self):
        record=next(x for x in self.client.get('/api/admin/functions').get_json()['data'] if x['id']=='search-reaction-cases')
        self.assertTrue(record['is_builtin'])
        result=self.client.put('/api/admin/functions/search-reaction-cases',json={'semantic':record['semantic']})
        self.assertEqual(result.status_code,200,result.get_json())
        self.assertEqual(self.client.delete('/api/admin/functions/search-reaction-cases').status_code,403)
        self.assertEqual(self.client.put('/api/admin/object-types/custom-assay',json={'parent_id':'custom-assay'}).status_code,422)
        self.assertEqual(self.client.delete('/api/admin/object-types/custom-assay').status_code,409)
        self.assertEqual(self.post('/api/admin/functions',{'id':'bad-effect','semantic':{'effect':'write'}}).status_code,422)

    def test_20_pdf_pages_and_structure_thumbnail(self):
        import base64,io
        from reportlab.pdfgen import canvas
        buf=io.BytesIO(); pdf=canvas.Canvas(buf)
        pdf.drawString(40,700,'Catalyst PDF fixture: isolated yield 81 percent.'); pdf.showPage()
        pdf.drawString(40,700,'Temperature was 70 C.'); pdf.save()
        r=self.post('/api/documents',{'format':'pdf','name':'PDF test fixture','source_ref':'test:pdf',
                                    'content':base64.b64encode(buf.getvalue()).decode()})
        self.assertEqual(r.status_code,200,r.get_json())
        self.assertEqual(r.get_json()['data']['pages'],2)
        image=self.client.get('/api/structures/depict.svg?smiles=CCO')
        self.assertEqual(image.status_code,200)
        self.assertIn(b'<svg',image.data)

if __name__=='__main__': unittest.main(verbosity=2)

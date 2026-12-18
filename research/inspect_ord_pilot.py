"""Read ORD parquet without touching application DBs; preserve source field semantics.

Run in chem-ontology; provide ORD_VENDOR_DIR if ord_schema lives outside the env.
The normalized output is a staging artifact, not expert-reviewed chemistry data.
"""
import collections
import hashlib
import json
import os
import sys
from pathlib import Path

if os.environ.get('ORD_VENDOR_DIR'):
    sys.path.insert(0, os.environ['ORD_VENDOR_DIR'])
import duckdb
from google.protobuf.json_format import MessageToDict
from ord_schema.proto import reaction_pb2

ROOT=Path(__file__).resolve().parent/'ord_pilot'

def first_identifier(compound, kind):
    return next((i.get('value') for i in compound.get('identifiers',[])
                 if i.get('type')==kind),None)

def main():
    manifest=json.loads((ROOT/'manifest.json').read_text())
    conn=duckdb.connect()
    datasets=[]
    total=collections.Counter()
    ids=set()
    cases=[]
    all_reactions=[]
    for info in manifest['files']:
        path=ROOT/info['path']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==info['sha256']
        metadata={key.decode():value.decode() for _,key,value in
                  conn.execute('select * from parquet_kv_metadata(?)',[str(path)]).fetchall()
                  if key.startswith(b'ord.')}
        coverage=collections.Counter()
        analysis_types=collections.Counter()
        measurement_types=collections.Counter()
        role_counts=collections.Counter()
        temperatures=set()
        times=set()
        zero_yields=0
        yields=[]
        desired_yields=[]
        ambient_records=0
        for rid,blob in conn.execute('select reaction_id,reaction from read_parquet(?)',[str(path)]).fetchall():
            message=reaction_pb2.Reaction()
            message.ParseFromString(blob)
            d=MessageToDict(message,preserving_proto_field_name=True)
            assert d.get('reaction_id')==rid
            assert rid not in ids, 'Duplicate reaction ID across selected datasets'
            ids.add(rid)
            coverage['records']+=1
            inputs=[]
            for key,inp in d.get('inputs',{}).items():
                for ci,component in enumerate(inp.get('components',[])):
                    role=component.get('reaction_role','UNSPECIFIED')
                    role_counts[role]+=1
                    inputs.append({'input_key':key,'role':role,'smiles':first_identifier(component,'SMILES'),
                                   'name':first_identifier(component,'NAME'),
                                   'amount':component.get('amount'),
                                   'source_pointer':f'/inputs/{key.replace("~","~0").replace("/","~1")}/components/{ci}'})
            conditions=d.get('conditions',{})
            setpoint=conditions.get('temperature',{}).get('setpoint')
            if conditions.get('temperature',{}).get('control',{}).get('type')=='AMBIENT':
                ambient_records+=1
            if setpoint:
                coverage['temperature_setpoint']+=1
                temperatures.add(json.dumps(setpoint,sort_keys=True))
            if any(x.get('role')=='SOLVENT' for x in inputs): coverage['solvent_role']+=1
            if any(x.get('role')=='CATALYST' for x in inputs): coverage['catalyst_role']+=1
            if any(x.get('role')=='REACTANT' for x in inputs): coverage['reactant_role']+=1
            if any(x.get('role')=='REACTANT' and x.get('smiles') for x in inputs): coverage['reactant_smiles']+=1
            outputs=[]
            has_yield=False
            has_time=False
            for oi,outcome in enumerate(d.get('outcomes',[])):
                reaction_time=outcome.get('reaction_time')
                if reaction_time:
                    has_time=True
                    times.add(json.dumps(reaction_time,sort_keys=True))
                for pi,product in enumerate(outcome.get('products',[])):
                    measurements=[]
                    for mi,measurement in enumerate(product.get('measurements',[])):
                        measurement_types[measurement.get('type','UNSPECIFIED')]+=1
                        analysis=outcome.get('analyses',{}).get(measurement.get('analysis_key'),{})
                        if measurement.get('type')=='YIELD':
                            has_yield=True
                            value=measurement.get('percentage',{}).get('value')
                            if value is not None:
                                yields.append(value)
                                zero_yields+=value==0
                                if product.get('is_desired_product') is True:
                                    desired_yields.append(value)
                            if analysis.get('type'): analysis_types[analysis['type']]+=1
                        measurements.append({'raw':measurement,'analysis':analysis,
                                             'source_pointer':f'/outcomes/{oi}/products/{pi}/measurements/{mi}'})
                    outputs.append({'smiles':first_identifier(product,'SMILES'),
                                    'reported_role':product.get('reaction_role'),
                                    'is_desired_product':product.get('is_desired_product'),
                                    'reaction_time':reaction_time,'measurements':measurements,
                                    'outcome_index':oi,'source_pointer':f'/outcomes/{oi}/products/{pi}'})
            if has_time: coverage['reaction_time']+=1
            if has_yield: coverage['yield_measurement']+=1
            if any(p.get('smiles') for p in outputs): coverage['product_smiles']+=1
            provenance=d.get('provenance',{})
            source={k:provenance[k] for k in ['doi','publication_url','patent'] if provenance.get(k)}
            if source: coverage['publication_reference']+=1
            cases.append({'case_id':rid,'dataset_id':metadata.get('ord.dataset_id'),
                          'dataset_name':metadata.get('ord.name'),'source_revision':manifest['revision'],
                          'source_file':info['path'],'source_sha256':info['sha256'],
                          'source_record_id':rid,'inputs':inputs,'conditions':conditions,
                          'outcomes':outputs,'publication':source,
                          'review_status':'unreviewed','evidence_level':'structured_source_record',
                          'limitations':['No source-document page/paragraph verification performed',
                                         'A YIELD label alone does not establish isolated-yield comparability']})
            all_reactions.append({'dataset_id':metadata.get('ord.dataset_id'),'reaction':d})
        item={'file':info['path'],'name':metadata.get('ord.name'),
              'description':metadata.get('ord.description'),'coverage_counts':dict(coverage),
              'component_role_counts':dict(role_counts),'yield_analysis_types':dict(analysis_types),
              'measurement_type_counts':dict(measurement_types),'ambient_temperature_records':ambient_records,
              'distinct_temperature_setpoints':len(temperatures),'distinct_reaction_times':len(times),
              'yield_measurements':len(yields),'zero_yield_measurements':zero_yields,
              'explicit_desired_product_yield_measurements':len(desired_yields),
              'explicit_desired_product_zero_yield_measurements':sum(v==0 for v in desired_yields),
              'yield_range':[min(yields),max(yields)] if yields else None}
        datasets.append(item)
        total.update(coverage)
        print(json.dumps(item,ensure_ascii=False),flush=True)
    profile={'revision':manifest['revision'],'license':manifest['license'],
             'schema_parser':'ord-schema 0.9.6; protobuf decoding and pilot projection only, not expert or full ORD semantic validation',
             'datasets':datasets,'total_coverage_counts':dict(total),
             'total_unique_reactions':len(ids),'selection_bias':manifest['selection'],
             'application_database_modified':False}
    (ROOT/'profile.json').write_text(json.dumps(profile,ensure_ascii=False,indent=2))
    (ROOT/'staging_cases.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in cases))
    (ROOT/'decoded_source_records.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in all_reactions))
    # Lightweight integrity checks: counts, unique source IDs, manifest hash and roundtrip parse.
    assert len(cases)==len(all_reactions)==len(ids)==total['records']
    print('TOTAL',json.dumps(dict(total)),flush=True)
    conn.close()

if __name__=='__main__':
    main()

#!/usr/bin/env python3
"""Provider-neutral embedding import and evidence-only SQL Server retrieval.

Local commands use the standard library. Database commands lazily require pyodbc
and an explicitly named connection-string environment variable. No model calls.
"""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
DIMENSIONS = 1536

def _no_duplicates(pairs):
    value={}
    for key,item in pairs:
        if key in value:
            raise ValueError(f'Duplicate JSON key: {key}')
        value[key]=item
    return value

def read_json(path):
    path=Path(path)
    if path.stat().st_size>10_000_000:
        raise ValueError('JSON input exceeds the 10 MB contract limit')
    def reject_constant(value):
        raise ValueError(f'Non-finite JSON number: {value}')
    return json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=_no_duplicates,parse_constant=reject_constant)

def write_json(path,data):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')

def corpus(root=ROOT):
    result={}
    with (root/'data/risks.csv').open(newline='',encoding='utf-8') as source:
        for risk in csv.DictReader(source):
            text=(f"Risk ID: {risk['risk_id']}\nProject: {risk['project_id']}\n"
                  f"Risk: {risk['description']}\nMitigation: {risk['mitigation']}")
            result[risk['risk_id']]={'risk_id':risk['risk_id'],'project_id':risk['project_id'],
                'content_text':text,'content_sha256':hashlib.sha256(text.encode('utf-16le')).hexdigest()}
    return result

def model_signature(value):
    if not isinstance(value,str) or not value.strip() or value!=value.strip() or len(value.encode('utf-16le'))>256:
        raise ValueError('model_id must be a nonempty, unpadded provider/model/revision/preprocessing signature of at most 128 UTF-16 units')
    return value

def vector(value):
    if not isinstance(value,list) or len(value)!=DIMENSIONS:
        raise ValueError(f'Expected exactly {DIMENSIONS} dimensions')
    normalized=[]
    for item in value:
        if isinstance(item,bool) or not isinstance(item,(float,int)) or not math.isfinite(item):
            raise ValueError('Vector elements must be finite JSON numbers, not strings or booleans')
        try:
            numeric=struct.unpack('<f',struct.pack('<f',item))[0]
        except (OverflowError,struct.error) as exc:
            raise ValueError('Vector value exceeds float32 range') from exc
        if not math.isfinite(numeric):
            raise ValueError('Vector value exceeds float32 range')
        normalized.append(numeric)
    if not any(item!=0 for item in normalized):
        raise ValueError('A zero vector cannot be used for cosine distance')
    return normalized

def validate_payload(payload,source=None):
    source=corpus() if source is None else source
    if not isinstance(payload,dict) or payload.get('schema_version')!=1 or type(payload.get('schema_version')) is not int:
        raise ValueError('Expected schema_version 1 JSON object')
    if type(payload.get('dimensions')) is not int or payload.get('dimensions')!=DIMENSIONS:
        raise ValueError('Payload dimensions do not match VECTOR(1536)')
    model=model_signature(payload.get('model_id'))
    records=payload.get('records')
    if not isinstance(records,list) or not 1<=len(records)<=1000:
        raise ValueError('Expected 1 to 1000 records')
    seen=set()
    cleaned=[]
    for row in records:
        if not isinstance(row,dict):
            raise ValueError('Each record must be an object')
        risk_id=row.get('risk_id')
        if not isinstance(risk_id,str) or risk_id not in source or risk_id in seen:
            raise ValueError('Unknown or duplicate risk_id')
        seen.add(risk_id)
        digest=row.get('content_sha256')
        if not isinstance(digest,str) or not re.fullmatch('[0-9a-fA-F]{64}',digest) or digest.lower()!=source[risk_id]['content_sha256']:
            raise ValueError(f'Stale or invalid corpus hash for {risk_id}')
        cleaned.append({'risk_id':risk_id,'content_sha256':digest.lower(),'embedding':vector(row.get('embedding'))})
    return {'schema_version':1,'model_id':model,'dimensions':DIMENSIONS,'records':cleaned}

def validate_query(payload):
    if not isinstance(payload,dict) or type(payload.get('dimensions')) is not int or payload.get('dimensions')!=DIMENSIONS:
        raise ValueError('Query must declare 1536 dimensions')
    return {'model_id':model_signature(payload.get('model_id')),'dimensions':DIMENSIONS,
        'embedding':vector(payload.get('embedding')),'case_id':payload.get('case_id'),
        'query_text':payload.get('query_text')}

def database(env_name):
    connection=os.environ.get(env_name)
    if not connection:
        raise ValueError(f'Set {env_name} explicitly for the chosen SQL Server database')
    try:
        import pyodbc
        return pyodbc.connect(connection,timeout=15)
    except ImportError:
        raise RuntimeError('Database commands require pyodbc and a compatible Microsoft ODBC driver; local validation does not') from None
    except Exception:
        raise RuntimeError('Database connection failed; check the chosen server, authentication, driver, and encryption settings locally') from None

def fetch_rows(cursor):
    columns=[c[0] for c in cursor.description]
    return [dict(zip(columns,row)) for row in cursor.fetchall()]

def import_embeddings(payload,env_name):
    with database(env_name) as connection:
        try:
            cursor=connection.cursor()
            cursor.execute('EXEC pm.ImportRiskEmbeddings @payload=?;',json.dumps(payload,allow_nan=False))
            result=fetch_rows(cursor)
            connection.commit()
            return result
        except Exception:
            connection.rollback()
            raise RuntimeError('Embedding import failed; check schema deployment, role permissions, corpus hashes, and vector contract. No partial batch was committed.') from None

def search(query,env_name,project_id=None,top_k=5,max_distance=None):
    if project_id is not None and not re.fullmatch('PRJ-[0-9]{3}',project_id):
        raise ValueError('project_id must use the fixture PRJ-000 format')
    if not 1<=top_k<=20 or (max_distance is not None and (not math.isfinite(max_distance) or not 0<=max_distance<=2)):
        raise ValueError('top_k must be 1 to 20 and max_distance must be 0 to 2')
    with database(env_name) as connection:
        try:
            cursor=connection.cursor()
            cursor.execute('EXEC pm.SearchRiskMitigations @query_embedding_json=?, @model_id=?, @project_id=?, @top_k=?, @max_distance=?;',
                json.dumps(query['embedding'],allow_nan=False),query['model_id'],project_id,top_k,max_distance)
            evidence=fetch_rows(cursor)
            if not cursor.nextset():
                raise RuntimeError('Expected coverage result set')
            coverage=fetch_rows(cursor)
        except Exception:
            raise RuntimeError('Risk retrieval failed; check schema deployment, role permissions, model signature, and query vector contract') from None
    for row in evidence:
        row['status_date']=row['status_date'].isoformat()
    return {'case_id':query.get('case_id'),'query_text':query.get('query_text'),
        'mode':'exact_cosine_vector_retrieval','evidence':evidence,'coverage':coverage,
        'answer_policy':'Return stored risk and mitigation evidence only. No generated recommendation or approval is implied.'}

def evaluate(cases,results):
    indexed={row['case_id']:row for row in results}
    if len(indexed)!=len(results) or set(indexed)!={case['case_id'] for case in cases}:
        raise ValueError('Provide exactly one actual search result for every evaluation case')
    known=set(corpus())
    rows=[]
    for case in cases:
        evidence=indexed[case['case_id']]['evidence']
        found={r['risk_id'] for r in evidence}
        if not found<=known:
            raise ValueError('A result contains an unknown evidence risk ID')
        expected=set(case['expected_risk_ids'])
        recall=len(found & expected)/len(expected) if expected else None
        rows.append({'case_id':case['case_id'],'returned_risk_ids':sorted(found),
            'recall_at_returned_k':recall,'abstained':not found,
            'passed':(recall==1) if expected else not found})
    return {'classification':'Manual synthetic smoke evaluation; not a production accuracy estimate',
        'evaluated_cases':len(rows),'passed_cases':sum(r['passed'] for r in rows),'cases':rows}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    export=commands.add_parser('corpus'); export.add_argument('--output',required=True)
    for name in ('validate','import'):
        command=commands.add_parser(name); command.add_argument('--payload',required=True)
        if name=='import': command.add_argument('--connection-env',default='PM_SQL_CONNECTION_STRING')
    retrieval=commands.add_parser('search')
    retrieval.add_argument('--query',required=True); retrieval.add_argument('--output',required=True)
    retrieval.add_argument('--connection-env',default='PM_SQL_CONNECTION_STRING')
    retrieval.add_argument('--project-id'); retrieval.add_argument('--top-k',type=int,default=5)
    retrieval.add_argument('--max-distance',type=float)
    evaluation=commands.add_parser('evaluate'); evaluation.add_argument('--results',required=True); evaluation.add_argument('--output',required=True)
    args=parser.parse_args()
    try:
        if args.command=='corpus':
            rows=list(corpus().values())
            write_json(args.output,{'synthetic':True,'hash_encoding':'UTF-16LE','records':rows})
            print(f'Exported {len(rows)} source texts. No embeddings were generated.')
        elif args.command in ('validate','import'):
            payload=validate_payload(read_json(args.payload))
            if args.command=='validate': print(f"Validated {len(payload['records'])} vectors against current source hashes; no database or model call.")
            else: print(json.dumps(import_embeddings(payload,args.connection_env)))
        elif args.command=='search':
            result=search(validate_query(read_json(args.query)),args.connection_env,args.project_id,args.top_k,args.max_distance)
            write_json(args.output,result); print(f"Wrote {len(result['evidence'])} stored evidence records and embedding coverage.")
        else:
            report=evaluate(read_json(ROOT/'ai/evaluation.json')['cases'],read_json(args.results))
            write_json(args.output,report); print(f"Evaluated {report['evaluated_cases']} submitted retrieval results; {report['passed_cases']} passed their smoke criteria.")
    except (ValueError,RuntimeError,OSError,KeyError,TypeError) as exc:
        parser.exit(2,f'{exc}\n')

if __name__=='__main__':
    main()

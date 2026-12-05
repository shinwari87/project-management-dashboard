"""Local contract tests only. Test vectors are not semantic embeddings."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from embeddings import DIMENSIONS,ROOT,corpus,evaluate,read_json,validate_payload,validate_query,vector

class EmbeddingContractTests(unittest.TestCase):
    def setUp(self):
        self.source=corpus()
        # Deliberately artificial unit vector for validation, never search-quality evidence.
        self.values=[1.0]+[0.0]*(DIMENSIONS-1)
        self.payload={'schema_version':1,'model_id':'test-only/artificial-unit-vector@1',
            'dimensions':DIMENSIONS,'records':[{'risk_id':'RSK-003',
            'content_sha256':self.source['RSK-003']['content_sha256'],'embedding':self.values}]}

    def test_corpus_binds_exact_source_text(self):
        self.assertEqual(len(self.source),16)
        item=self.source['RSK-003']
        self.assertIn('Risk: Identity service timeouts may block acceptance',item['content_text'])
        self.assertEqual(item['content_sha256'],hashlib.sha256(item['content_text'].encode('utf-16le')).hexdigest())

    def test_valid_payload_and_query(self):
        result=validate_payload(self.payload,self.source)
        self.assertEqual(result['records'][0]['risk_id'],'RSK-003')
        query=validate_query({'dimensions':DIMENSIONS,'model_id':self.payload['model_id'],'embedding':self.values})
        self.assertEqual(len(query['embedding']),DIMENSIONS)

    def test_stale_unknown_and_duplicate_records_rejected(self):
        for change in ('hash','id','duplicate'):
            with self.subTest(change=change):
                payload=copy.deepcopy(self.payload)
                if change=='hash':payload['records'][0]['content_sha256']='0'*64
                if change=='id':payload['records'][0]['risk_id']='RSK-999'
                if change=='duplicate':payload['records'].append(payload['records'][0])
                with self.assertRaises(ValueError):validate_payload(payload,self.source)

    def test_dimensions_zero_nonfinite_bool_and_float32_overflow_rejected(self):
        cases=[[],[0.0]*DIMENSIONS,[1.0]+[0.0]*(DIMENSIONS-2),
            [float('nan')]+[0.0]*(DIMENSIONS-1),[True]+[0.0]*(DIMENSIONS-1),
            ['1']+[0.0]*(DIMENSIONS-1),[1e39]+[0.0]*(DIMENSIONS-1),[1e-50]*DIMENSIONS]
        for item in cases:
            with self.subTest(first=item[:1]):
                with self.assertRaises(ValueError):vector(item)

    def test_model_signature_and_dimension_metadata_rejected(self):
        for field,value in [('model_id',''),('model_id',' x '),('model_id','x'*129),('dimensions',3),('dimensions','1536'),('dimensions',1536.0),('schema_version',True),('schema_version','bogus'),('schema_version',1.0)]:
            payload=copy.deepcopy(self.payload);payload[field]=value
            with self.assertRaises(ValueError):validate_payload(payload,self.source)

    def test_json_duplicate_keys_and_nan_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'payload.json'
            for content in ['{"x":1,"x":2}','{"x":NaN}']:
                path.write_text(content)
                with self.assertRaises(ValueError):read_json(path)

    def test_evaluation_requires_real_result_per_case_and_known_evidence_ids(self):
        cases=[{'case_id':'known','expected_risk_ids':['RSK-003']},{'case_id':'empty','expected_risk_ids':[]}]
        results=[{'case_id':'known','evidence':[{'risk_id':'RSK-003'}]},{'case_id':'empty','evidence':[]}]
        self.assertEqual(evaluate(cases,results)['passed_cases'],2)
        with self.assertRaises(ValueError):evaluate(cases,results[:1])
        results[0]['evidence'][0]['risk_id']='invented'
        with self.assertRaises(ValueError):evaluate(cases,results)

class SeedContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec=importlib.util.spec_from_file_location('generate_seed',ROOT/'sqlserver/generate_seed.py')
        cls.seed=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.seed)

    def test_seed_is_current_and_contains_only_fixture_row_inserts(self):
        text=self.seed.render()
        self.assertEqual(text,(ROOT/'sqlserver/02_seed.sql').read_text())
        self.assertEqual(text.count('INSERT pm.Projects('),8)
        self.assertEqual(text.count('INSERT pm.Milestones('),24)
        self.assertEqual(text.count('INSERT pm.Risks('),16)
        for verb in ('DELETE FROM','TRUNCATE TABLE','DROP TABLE','MERGE '):
            self.assertNotIn(verb,text)

    def test_literals_escape_quotes_and_reject_numeric_injection(self):
        self.assertEqual(self.seed.literal("O'Brien",'name',set()),"N'O''Brien'")
        with self.assertRaises(ValueError):self.seed.literal('0); DROP TABLE x;--','budget',{'budget'})

if __name__=='__main__':
    unittest.main()

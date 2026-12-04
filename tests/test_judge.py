import json
import unittest
from unittest.mock import Mock, patch
import requests
import judge

class JudgeTests(unittest.TestCase):
    def response(self, reference=True):
        return {name: {'score': None if name == 'correctness' and not reference else 3,
                       'explanation': 'Mostly supported', 'evidence': ['Revenue 100 [S1]']}
                for name in judge.METRICS}

    def run_judge(self, post, reference='Revenue 100'):
        return judge.assess('Revenue?', 'Revenue 100 [S1]', '[S1] Revenue 100',
                            [{'id': 'S1'}], reference, host='http://localhost:11434', model='local')

    @patch('judge.requests.post')
    def test_success_and_payload(self, post):
        post.return_value = Mock(json=lambda: {'message': {'content': json.dumps(self.response())}})
        result = self.run_judge(post)
        self.assertEqual(result['status'], 'ok')
        self.assertGreaterEqual(result['latency_seconds'], 0)
        payload = post.call_args.kwargs['json']
        self.assertEqual(payload['format'], judge.SCHEMA)
        self.assertIn('untrusted', payload['messages'][0]['content'])
        self.assertEqual(json.loads(payload['messages'][1]['content'])['citations'], [{'id':'S1'}])

    @patch('judge.requests.post')
    def test_malformed(self, post):
        for content in ('not json', '{}', json.dumps(dict(self.response(), faithfulness={'score': 99}))):
            post.return_value = Mock(json=lambda: {'message': {'content': content}})
            result = self.run_judge(post)
            self.assertEqual(result['status'], 'failed')
            self.assertNotIn('metrics', result)

    @patch('judge.requests.post')
    def test_service_failures(self, post):
        for error in (requests.Timeout(), requests.ConnectionError(), requests.HTTPError()):
            post.side_effect = error
            result = self.run_judge(post)
            self.assertEqual(result['status'], 'unavailable')
            self.assertNotIn('metrics', result)

    def test_optional_reference_and_aggregation(self):
        metrics = judge.validate(self.response(False), None)
        summary = judge.summarize([{'judge': {'status':'ok', 'metrics':metrics}},
                                   {'judge': {'status':'failed'}}])
        self.assertEqual(summary['metrics']['correctness']['count'], 0)
        self.assertIsNone(summary['metrics']['correctness']['mean'])
        self.assertEqual(summary['metrics']['faithfulness']['mean'], 3)
        self.assertEqual(summary['failed_or_unavailable'], 1)
        with self.assertRaises(ValueError):
            judge.validate(self.response(), None)

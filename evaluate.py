"""Local evaluation. Synthetic fixture mode checks plumbing, not model quality."""
import argparse
import json
import re
import time
import os
import config
import judge
from pathlib import Path
import pipeline
import rag

def tokens(text):
    return set(re.findall(r'\w+', text.lower()))

def metrics(answer, context, retrieved, expected, reference):
    relevant = set(retrieved) & set(expected or [])
    words = tokens(answer)
    facts = tokens(reference or '')
    return dict(context_precision=(len(relevant) / len(retrieved) if retrieved else 0) if expected is not None else None,
                retrieval_recall=len(relevant) / len(expected) if expected else None,
                faithfulness_token_overlap=len(words & tokens(context)) / len(words) if words else 0,
                accuracy_reference_token_recall=len(words & facts) / len(facts) if facts else None)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--dataset', default='evaluation/examples.json')
    parser.add_argument('--output', default='evaluation/report.json')
    parser.add_argument('--judge', action='store_true')
    parser.add_argument('--judge-model', default=os.environ.get('JUDGE_MODEL', config.CHAT_MODEL))
    parser.add_argument('--judge-host', default=os.environ.get('JUDGE_HOST', config.OLLAMA_HOST))
    parser.add_argument('--judge-timeout', type=float, default=float(os.environ.get('JUDGE_TIMEOUT', '120')))
    args = parser.parse_args()
    if args.judge_timeout <= 0:
        parser.error('--judge-timeout must be positive')
    results = []
    for case in json.loads(Path(args.dataset).read_text(encoding='utf-8')):
        start = time.perf_counter()
        result = {}
        try:
            if args.live:
                system, prompt, sources = pipeline.prepare(case['question'])
                answer = rag.ask_ollama_chat(system, prompt)
                context = prompt.rsplit('\n\nQuestion:', 1)[0]
                retrieved = [s['code'] for s in sources]
            else:
                answer, context, retrieved = case['example_answer'], case['context'], case['retrieved']
                sources = case.get('citations', [])
            pipeline_latency = time.perf_counter() - start
            result = metrics(answer, context, retrieved, case.get('expected_sources'), case.get('reference'))
            result['pipeline_latency_seconds'] = pipeline_latency if args.live else None
            result.update(status='ok', answer=answer, retrieved_context=context, citations=sources,
                          reference=case.get('reference'))
            result['mode'] = 'live retrieval and generation' if args.live else 'synthetic metric fixture only'
            if args.judge:
                result['judge'] = judge.assess(case['question'], answer, context, sources,
                    case.get('reference'), host=args.judge_host, model=args.judge_model,
                    timeout=args.judge_timeout)
        except Exception as error:
            result = {'error': type(error).__name__, 'status': 'unavailable',
                      'help': 'Check matching documents, Ollama service and installed models.'}
            if args.judge:
                result['judge'] = {'status': 'unavailable', 'error': 'PipelineUnavailable',
                                   'latency_seconds': None, 'model': args.judge_model}
        results.append(dict(question=case['question'], **result))
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    aggregate = {}
    for name in ('context_precision', 'retrieval_recall', 'faithfulness_token_overlap', 'accuracy_reference_token_recall', 'pipeline_latency_seconds'):
        values = [r[name] for r in results if r.get(name) is not None]
        aggregate[name] = {'count': len(values), 'mean': sum(values)/len(values) if values else None}
    report = {'notice': 'Judge scores and lexical metrics are fallible assessments, not ground truth.',
              'results': results, 'summary': aggregate, 'judge_summary': judge.summarize(results)}
    Path(args.output).write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    main()

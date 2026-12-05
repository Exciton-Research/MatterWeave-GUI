"""Published browser comparisons, including byte-preserving gzip reports.

Keep this transport adapter separate from the historical coordinate reader
whose exact source hashes identify the recorded scientific movies.
"""

import gzip
import json


def study_catalog(workspace):
    result=workspace.studies()
    for study in result['studies']:
        engine=workspace.path(study['protocol']).parent.parent
        reports=engine/'benchmarks/results'/study['name']
        study['available_reports']=[workspace.relative(reports/name) for name in
            ('analysis.json','analysis.json.gz','verification.json','publication-verification.json')
            if (reports/name).is_file()]
    return result


def study_result(workspace,name):
    if name not in ('copper-precision','copper-sampling'):
        raise ValueError('Choose a supported recorded comparison report')
    engine=next((p for p in (workspace.root/'matterweave',workspace.root)
        if (p/'paper/copper-precision-protocol.json').exists()),None)
    if engine is None: raise ValueError('MatterWeave checkout is not in this workspace')
    path=engine/'benchmarks/results'/name/'analysis.json'
    if not path.exists(): path=path.with_suffix('.json.gz')
    if not path.exists():
        return dict(name=name,diagnostics=[],interactions=[],status='No complete published analysis yet')
    path=workspace.path(workspace.relative(path))
    opener=gzip.open if path.suffix=='.gz' else open
    with opener(path,'rt',encoding='ascii') as stream: report=json.load(stream)
    diagnostics=[]; interactions=[]
    for row in report.get('diagnostics',[]):
        if name=='copper-precision':
            decision=row['result']; label=row['kind']; context=[row.get(k,'') for k in ('model','sampler','particles','state')]
        else:
            label=row['name']; context=row['context']; estimate=row['estimate']; margin=row['margin_GPa']
            decision=dict(estimate=estimate,comparison='within_margin' if row['within_margin'] else
                'resolved_difference' if estimate['lower']>margin or estimate['upper'] < -margin else 'inconclusive')
        diagnostics.append(dict(label=label,context=context,**decision))
    if name=='copper-precision':
        for row in report['paths']:
            if row['window']!='primary': continue
            interactions.append(dict(model=row['model'],sampler=row['sampler'],particles=row['particles'],
                result=row['microscopic']['contrasts']['interaction']['total'],
                components=row['microscopic']['contrasts']['interaction']['components']))
    return dict(name=name,source=workspace.relative(path),diagnostics=diagnostics,interactions=interactions,
        status='Recorded pointwise comparisons; no global convergence certificate')

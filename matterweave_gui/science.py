"""Read recorded parent-level elastic responses without recomputing statistics."""

from math import isfinite


def condition_value(record, key):
    value = record.get(key)
    return 'Not recorded' if value is None else str(value)


def filter_cases(records, selections):
    return {key:record for key,record in records.items() if all(
        value == 'All' or condition_value(record,field) == value for field,value in selections.items())}


def _interval(value):
    if value is None:
        return None
    fields = ('mean','lower','upper')
    if not all(isinstance(value.get(k),(int,float)) and not isinstance(value[k],bool) and isfinite(value[k]) for k in fields):
        raise ValueError('scientific interval needs finite mean and bounds')
    if not value['lower'] <= value['mean'] <= value['upper']:
        raise ValueError('scientific interval bounds are reversed')
    return {k:float(value[k]) for k in fields}


def science_entries(report):
    """Accept the published path or stress-convention analysis schemas."""
    entries = []
    transformed = report.get('schema') in ('matterweave-copper-stress-v1', 'matterweave-copper-ensemble-v1')
    if not transformed and not all(k in report for k in ('settings','paths','replica_stiffness')):
        raise ValueError('choose a copper path or stress-convention analysis.json')
    for path in report['paths']:
        if transformed:
            responses = [(name,'C44',path[name]) for name in ('cauchy','second_piola')]
        else:
            responses = [('cauchy',name,value) for name,value in path['components'].items()]
        for convention,quantity,response in responses:
            if any(response['states'][key].get('n')!=8 or response['states'][key].get('degrees')!=7 for key in 'ABCD'):
                raise ValueError('this scientific view requires recorded eight-parent state intervals')
            states = {key:_interval(response['states'][key]) for key in 'ABCD'}
            if any(value is None for value in states.values()):
                raise ValueError('four recorded states are required')
            fractions = {key:_interval(response['volume_fractions'][key]) for key in ('original','reverse')}
            contrasts = {key:_interval(value) for key,value in response['contrasts'].items()}
            campaign = path['campaign']
            model = path.get('model','mishin' if campaign=='mishin' else 'u3')
            particles = path.get('particles',1372 if campaign=='large' else 864)
            engine_label={'native':'MatterWeave','lammps':'LAMMPS'}.get(path['engine'],path['engine'])
            stress_label={'cauchy':'Cauchy','second_piola':'Second Piola'}[convention]
            label = f"{model} | N={particles} | {engine_label} | {quantity} | {stress_label}"
            entries.append(dict(label=label,model=model,particles=particles,engine=path['engine'],
                quantity=quantity,convention=convention,states=states,fractions=fractions,contrasts=contrasts))
    if not entries or len({e['label'] for e in entries}) != len(entries):
        raise ValueError('scientific results are empty or ambiguous')
    return entries


def interval_text(value, unit=''):
    if value is None:
        return 'Withheld: total interval includes zero'
    return f"{value['mean']:.6f} [{value['lower']:.6f}, {value['upper']:.6f}] {unit}".rstrip()

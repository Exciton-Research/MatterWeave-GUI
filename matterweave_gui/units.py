"""Explicit numerical unit labels; these never convert simulation values."""

CONVENTIONS = {
    'reduced': dict(name='Reduced units (k_B = 1)', time_unit='reduced time',
                    units=dict(potential='reduced energy', kinetic='reduced energy',
                               total='reduced energy', temperature='reduced temperature', pressure='reduced pressure')),
    'ev_angstrom_ps': dict(name='eV, angstrom, ps (k_B*T in eV)', time_unit='ps',
                          units=dict(potential='eV', kinetic='eV', total='eV',
                                     temperature='k_B*T (eV)', pressure='eV/angstrom^3')),
}
for _record in CONVENTIONS.values():
    _record['units'].update({name: _record['units']['pressure'] for name in ('pxx', 'pyy', 'pzz', 'pxy', 'pxz', 'pyz')})


def annotation(value):
    if value in (None, '', 'unspecified'):
        return None
    if not isinstance(value, str) or value not in CONVENTIONS:
        raise ValueError('Choose reduced units, eV/angstrom/ps, or unspecified units')
    return dict(version=1, convention=value, **CONVENTIONS[value], conversion=False)

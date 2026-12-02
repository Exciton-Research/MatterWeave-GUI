"""Scientific views retain saved uncertainty and stable condition identities."""
from copy import deepcopy
from unittest import TestCase

from matterweave_gui.science import filter_cases, science_entries, interval_text


def report():
    value=dict(mean=70.,lower=69.,upper=71.,n=8,degrees=7)
    response=dict(states={key:dict(value) for key in 'ABCD'},contrasts=dict(total=dict(value)),
                  volume_fractions=dict(original=None,reverse=dict(mean=1.2,lower=1.1,upper=1.3)))
    return dict(schema='matterweave-copper-stress-v1',paths=[dict(campaign='baseline',engine='native',
        particles=864,model='u3',cauchy=response,second_piola=deepcopy(response))])


class Science(TestCase):
    def test_parent_counts_must_be_declared(self):
        r=report();r['paths'][0]['cauchy']['states']['A'].pop('n')
        with self.assertRaisesRegex(ValueError,'eight-parent'):science_entries(r)

    def test_filters_keep_missing_fields_distinct_and_do_not_mutate(self):
        records={'0':dict(model='u3',target=300,particles=108),'1':dict(model='u3',target=600,particles=108),
                 '2':dict(model='mishin',target=600,particles=864),'3':{}}
        self.assertEqual(list(filter_cases(records,dict(model='u3',target='600',particles='All'))),['1'])
        self.assertEqual(list(filter_cases(records,dict(model='Not recorded'))),['3'])
        self.assertEqual(len(records),4)

    def test_conventions_and_unclipped_or_withheld_fractions(self):
        rows=science_entries(report())
        self.assertEqual([r['convention'] for r in rows],['cauchy','second_piola'])
        self.assertEqual(rows[0]['fractions']['reverse']['mean'],1.2)
        self.assertIn('Withheld',interval_text(rows[0]['fractions']['original']))
        self.assertEqual(interval_text(rows[0]['states']['A'],'GPa'),'70.000000 [69.000000, 71.000000] GPa')

    def test_invalid_and_ambiguous_analyses_fail_before_display(self):
        for bad in ({},dict(paths=[])):
            with self.assertRaises(ValueError):science_entries(bad)
        r=report();r['paths'].append(deepcopy(r['paths'][0]))
        with self.assertRaises(ValueError):science_entries(r)
        for wrong in (float('nan'),float('inf'),72.,True):
            r=report();r['paths'][0]['cauchy']['states']['A']['mean']=wrong
            with self.assertRaises(ValueError):science_entries(r)

import csv, json
from xml.etree import ElementTree
from build import HERE, ROOT, names,resolve_chain
marks=json.loads((HERE/'marks.json').read_text())
rows=list(csv.reader((ROOT/'docs/brand_alternatives.csv').open()))[1:]
# The supplied logo sheet covers 39 brands. The Wing Lok pilot has one
# additional text-only wordmark, pending review.
text_only={'Harbour Brew'}
assert len(marks)==39
assert {row[3] for row in rows}==set(marks)|text_only
assert len(rows)==len(marks)+len(text_only)
pilot=json.loads((ROOT/'tools/source/city/bonham_winglok.json').read_text())
for wall in pilot:
    for unit in wall['units']:
        if unit['style']=='mart' or unit['style'] in ('cafe','poster') and unit['en']:
            brand='Hour25 Mart' if unit['style']=='mart' else 'Harbour Brew'
            assert (unit['zh'],unit['en'])==(names[brand],brand.upper())
for _,original,_,name,*_ in rows:
    assert resolve_chain(original)==(names[name],name)
    if name in text_only: continue
    assert names[name] in ''.join(ElementTree.fromstring(marks[name]).itertext())
try:
    resolve_chain('UNKNOWN_CHAIN')
except KeyError:
    pass
else:
    raise AssertionError('unknown chain did not fail')
print(f'Verified {len(rows)} substitutions and {len(marks)} SVG labels.')

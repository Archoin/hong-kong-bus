import csv, json
from xml.etree import ElementTree
from build import HERE, ROOT, names,resolve_chain
marks=json.loads((HERE/'marks.json').read_text())
rows=list(csv.reader((ROOT/'docs/brand_alternatives.csv').open()))[1:]
assert len(rows)==len(marks)==39
for _,original,_,name,*_ in rows:
    assert resolve_chain(original)==(names[name],name)
    assert names[name] in ''.join(ElementTree.fromstring(marks[name]).itertext())
try:
    resolve_chain('UNKNOWN_CHAIN')
except KeyError:
    pass
else:
    raise AssertionError('unknown chain did not fail')
print('Verified all 39 substitutions and SVG labels.')

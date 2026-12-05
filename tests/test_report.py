import json
from pathlib import Path
from querymind.report import render


def test_report():
    r=json.loads((Path(__file__).resolve().parents[1]/'examples/holdout.json').read_text())
    page=render(r)
    assert '3,680/3,680' in page and '7.46%' in page
    assert '<table>' in page

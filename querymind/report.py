"""Build a standalone, escaped benchmark report from recorded evidence."""
import argparse
import html
import json
from pathlib import Path


def render(data):
    rows=[]
    for profile, r in data['summary'].items():
        native=r['native_steps']; total=r['execution_steps']+r['exploration_steps']; improvement=r['net_reduction_pct']
        rows.append(f'<tr><th scope="row">{html.escape(profile.title())}</th><td>{r["equal"]:,}/{r["queries"]:,}</td><td>{native:,}</td><td>{total:,}</td><td>{r["exploration_steps"]:,}</td><td class="{"good" if improvement>0 else "neutral" if improvement==0 else "bad"}">{improvement:+.2f}%</td></tr>')
    charts=[]
    for profile in ('cold','repeated','mutation'):
        r=data['summary'][profile]; ratio=(r['execution_steps']+r['exploration_steps'])/r['native_steps']; scale=max(1.,ratio)
        charts.append(f'<article><h3>{html.escape(profile.title())}</h3><div class="bar-label">Native SQLite · {r["native_steps"]:,}</div><div class="track"><div class="native" style="width:{100/scale:.2f}%"></div></div><div class="bar-label">QueryMind · {r["execution_steps"]+r["exploration_steps"]:,}</div><div class="track"><div class="adaptive" style="width:{100*ratio/scale:.2f}%"></div></div></article>')
    s=data['summary']['all']; seeds=', '.join(str(x) for x in data['seeds'])
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>QueryMind X — Benchmark evidence</title><style>
:root{{color-scheme:dark}}*{{box-sizing:border-box}}body{{margin:0;background:#0d1624;color:#edf2f7;font:16px/1.55 system-ui,sans-serif}}main{{max-width:1120px;margin:auto;padding:40px 22px}}h1{{font-size:clamp(2rem,5vw,3.6rem);letter-spacing:-.055em;margin:8px 0}}h2{{margin-top:35px}}.tag{{font-size:13px;letter-spacing:.13em;color:#75d6c0;text-transform:uppercase}}p{{color:#b6c7d9}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}}article,.metric{{padding:18px;background:#152437;border:1px solid #30445c;border-radius:12px}}.metric strong{{font-size:2rem;display:block;color:#75d6c0}}.metric span,.bar-label{{color:#b6c7d9;font-size:14px}}.track{{height:13px;border-radius:4px;background:#26364a;margin:5px 0 12px;overflow:hidden}}.native,.adaptive{{height:100%;background:#90a6c0}}.adaptive{{background:#55c3ad}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;min-width:720px;font-variant-numeric:tabular-nums}}th,td{{padding:12px;border-bottom:1px solid #30445c;text-align:right}}th:first-child{{text-align:left}}.good{{color:#75d6c0}}.bad{{color:#ffa0a0}}footer{{border-top:1px solid #30445c;margin-top:40px;padding-top:14px;color:#b6c7d9;font-size:14px}}</style></head><body><main><div class="tag">QueryMind X / Research prototype</div><h1>Measured, not projected.</h1><p>Online plan tournament · SQLite {html.escape(data['sqlite'])} · Synthetic paired workload · seeds {html.escape(seeds)} · {data['rows_per_database']:,} fact rows per database</p><div class="grid"><div class="metric"><span>Matching query answers</span><strong>{s['equal']:,}/{s['queries']:,}</strong></div><div class="metric"><span>Net VM work reduction</span><strong>{s['net_reduction_pct']:.2f}%</strong></div><div class="metric"><span>Physical alternative trials</span><strong>{s['probes']:,}</strong></div></div><h2>Workload comparison</h2><div class="grid">{''.join(charts)}</div><h2>Complete results</h2><div class="scroll"><table><thead><tr><th>Workload</th><th>Equivalent</th><th>Native VM steps</th><th>QueryMind total</th><th>Aborted trial steps</th><th>Reduction</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div><h2>Method and caveats</h2><p>{html.escape(data['method'])}</p><p>Every invocation is executed physically on both databases. A completed candidate trial provides the actual answer and is counted once. This is not a benchmark of uninstrumented wall-clock latency, arbitrary SQL, or production databases. Exploration can lose on individual invocations.</p><footer>Reproduce: python -m querymind.workload --first {data['seeds'][0]} --seeds {len(data['seeds'])} --rows {data['rows_per_database']} --output examples/holdout.json</footer></main></body></html>'''


def main():
    p=argparse.ArgumentParser();p.add_argument('--input',default='examples/holdout.json');p.add_argument('--output',default='examples/report.html');a=p.parse_args();dest=Path(a.output);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(render(json.loads(Path(a.input).read_text())),encoding='utf-8')

if __name__=='__main__': main()

#!/usr/bin/env python3
"""整片精剪的「飞书剪辑痕迹稿」：原逐字稿逐条列出，剪掉的灰色删除线，改字的红色。

用法（在精剪工作文件夹里）：
  python3 mkdoc_trace.py <工作文件夹> --title "示例_精剪" --src "source.mov" \
      --draft "示例_精剪" --dur "12:00 → 8:01" [--doc <已有文档token>]
工作文件夹里要有：原骨架.txt（jy_tighten --dump 的原样副本）、原字幕.srt（jy.py srt 原草稿）、全片.txt（改好的断句稿）。
不给 --doc 就新建文档；给了就整篇覆盖（overwrite + append），链接不变。打印文档 URL。
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse, html, json, os, re, subprocess

PUN = '，。？！、'
ap = argparse.ArgumentParser()
ap.add_argument('work'); ap.add_argument('--title', required=True); ap.add_argument('--src', required=True)
ap.add_argument('--draft', required=True); ap.add_argument('--dur', required=True)
ap.add_argument('--script', default='全片.txt'); ap.add_argument('--doc')
ap.add_argument('--glossary', default='{}', help='JSON：分词小写→显示，跟 cut.json 的 glossary 一致')
a = ap.parse_args()
W = a.work.rstrip('/') + '/'
gl = json.loads(a.glossary)

orig = [l.split('  #')[0].strip() for l in open(W + '原骨架.txt').read().split('\n')[1:] if l.strip()]
srt = open(W + '原字幕.srt').read().strip().split('\n\n')
times = [b.split('\n')[1].split(' --> ')[0] for b in srt]
assert len(orig) == len(times), (len(orig), len(times))

toks = []
for line in open(W + a.script).read().split('\n')[1:]:
    line = line.strip()
    if not line: continue
    whole = line.startswith('~'); line = line.lstrip('~')
    for p in line.split('|'):
        pun = ''
        while p and p[-1] in PUN: pun = p[-1] + pun; p = p[:-1]
        dele = whole
        if p.startswith('[') and p.endswith(']'): p = p[1:-1]; dele = True
        disp = None
        m = re.match(r'^(.*?)\{(.*)\}$', p)
        if m: p, disp = m.group(1), m.group(2)
        toks.append(dict(t=p, dele=dele, disp=disp, pun=pun))

e = lambda s: html.escape(s, quote=False)
out = []; k = 0; ndel = nfix = 0
for li, (ol, tm) in enumerate(zip(orig, times)):
    seg = []
    for t in ol.split('|'):
        x = toks[k]; k += 1
        assert x['t'] == t, (li, t, x)
        shown = '' if t == '␣' else t
        if x['dele']:
            if shown: seg.append(f'<del><span text-color="gray">{e(shown)}</span></del>'); ndel += 1
            continue
        d = x['disp'] if x['disp'] is not None else gl.get(t.lower())
        if d is not None and d != shown:
            nfix += 1
            if shown: seg.append(f'<del><span text-color="red">{e(shown)}</span></del>')
            if d: seg.append(f'<b><span text-color="red">{e(d)}</span></b>')
        else:
            seg.append(e(shown if t != '␣' else ' '))
        if x['pun']: seg.append(e(x['pun']))
    ts = tm[3:8] if tm.startswith('00:') else tm[:8]
    body = ''.join(seg).replace('</span></del><del><span text-color="gray">', '')
    out.append(f'<p><span text-color="gray">{ts}</span>　{body}</p>')
assert k == len(toks), (k, len(toks))

head = (f'<title>{e(a.title)} · 剪辑逐字稿</title>'
        '<callout emoji="✂️" background-color="light-gray" border-color="gray">'
        f'<p>原素材「{e(a.src)}」全部逐字稿（剪映识别，{len(orig)} 条字幕），按原时间排列。精剪后的草稿是剪映里的「{e(a.draft)}」，时长 {e(a.dur)}。</p>'
        '<p><del><span text-color="gray">灰色删除线</span></del> = 剪掉的（声音和字幕一起删）；<del><span text-color="red">红色删除线</span></del><b><span text-color="red">红字</span></b> = 字幕改字（声音保留）；只有红色删除线、没有红字的 = 字幕不显示这个字，声音保留。</p>'
        '<p>标点是剪辑时加的断句：句号处停顿稍长，逗号处短。字间超过 0.3 秒的停顿也都压短了，这一层在稿子上看不出来。</p>'
        '</callout>')
chunks = [out[i:i + 120] for i in range(0, len(out), 120)]
parts = [head + ''.join(chunks[0])] + [''.join(c) for c in chunks[1:]]
print(f'{len(orig)} 条，删 {ndel} 处，改字 {nfix} 处，分 {len(parts)} 段写入')

def run(args):
    r = subprocess.run(['lark-cli', 'docs'] + args, capture_output=True, text=True)
    j = json.loads(r.stdout[r.stdout.index('{'):])
    assert j.get('ok'), r.stdout[:800]
    return j

if a.doc:
    run(['+update', '--doc', a.doc, '--command', 'overwrite', '--content', parts[0]]); doc = a.doc
    url = f'<飞书链接>'
else:
    j = run(['+create', '--content', parts[0]])
    doc = j['data']['document']['document_id']; url = j['data']['document']['url']
for p in parts[1:]:
    run(['+update', '--doc', doc, '--command', 'append', '--content', p])
print(url)

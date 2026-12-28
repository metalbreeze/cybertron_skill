#!/usr/bin/env python3
"""界面文字：扫描、替换、核对。只用标准库。用法和写法规则见 references/ui-wording.md。

  scan  <目录或文件>...  [--flag] [--tests]   列出会显示的中文；--flag 只列疑似口语的，并给出改法
  apply <清单> [--root 目录] [--write]         按清单替换；不加 --write 只检查；有一条不符就全部不写
  table <清单>                                 把清单输出成 Markdown 对照表，给用户看
  check <旧目录> <新目录>                      核对两份源码只差中文；代码、变量、%d、${} 变了会列出来

清单格式（原样写，不用转义；"- [3] " 表示这句预期出现 3 次，不写就是 1 次）：
  @ frontend/src/pages/Cart.tsx
  - 不要了请点「删除」
  + 如不需要请点「删除」
"""
import argparse, pathlib, re, sys

EXTS = {'.ts', '.tsx', '.js', '.jsx', '.vue', '.html', '.go'}
SKIP_DIRS = {'node_modules', 'dist', 'build', '.git', 'vendor'}
CJK = re.compile(r'[\u4e00-\u9fff]')

# 疑似口语 → 建议。只是提示，要不要改、怎么改由人看上下文决定
COLLOQUIAL = [
    (r'还没有?', '暂无 / 尚未 / 未'),
    (r'(?<!还)没(?!有|收)|没有(?=保存|成功|改|移|动|收到|接收|绑定|勾选|建|删|叫)', '未 / 无 / …失败'),
    (r'不要了|不用了|的话', '如不需要 / 如需…'),
    (r'[改删用动选填]不了', '无法…'),
    (r'空着', '留空 / 为空'),
    (r'(?<!需)(?<!重)要(填|选|订|大于|改)', '请填写 / 需…'),
    (r'这里|那里', '此处'),
    (r'里面|下面|上面', '…中 / 下方 / 上方'),
    (r'点开|关掉|删掉|移走|放进|放回|建好', '打开 / 关闭 / 删除 / 移出 / 移入'),
    (r'试试|再点一次|再试|等它', '请重试'),
    (r'算出来|怎么算|正在算', '计算结果 / 算式 / 计算中'),
    (r'一下|就行|一直', '删去或换词'),
    (r'现在(?!的时间)', '当前'),
    (r'自己', '自行 / 单独 / 自身'),
    (r'刚被|刚刚|已经', '已'),
    (r'把(?!手)', '将'),
    (r'都(?=不|是|有|在|按|写|改|齐|填)', '均'),
    (r'会(?=自动|把|改|缩|压|排|新建)', '将'),
    (r'在用|没人用', '使用中 / 未使用'),
    (r'跑', '执行'),
    (r'不对(?=[，。"\'`]|$)', '错误 / 无效'),
    (r'出错了|不通(?!知|过)', '错误 / 失败'),
    (r'吗[？?]', '确认…？'),
    (r'只(看|改|填|新增|同步|显示|发|记)|仍留|这次', '仅 / 本次'),
    (r'名字', '名称'),
    (r'还(在|是|要|剩)|太[长大多短]了', '仍 / 仍为 / 剩余 / 过…'),
    (r'(?<!修)改(数量|好|成了|后的)|补(上|了)', '修改… / 补全 / 补充'),
    (r'自动建(?!议)', '自动新建'),
    (r'不能(改|删)(?!除)|不改', '不可修改 / 不能删除 / 未修改'),
    (r'看不到', '不可见'),
    (r'可以(?=留空|多选|选|加|再|到|在|直接|恢复)|随时可以', '可'),
    (r'不管', '无论'),
    (r'可能刚|到点', '可能已 / 执行时'),
]
COLLOQUIAL = [(re.compile(p), s) for p, s in COLLOQUIAL]


def is_test(p):
    return p.name.endswith('_test.go') or re.search(r'\.(test|spec)\.', p.name) is not None


def files(paths, tests):
    for raw in paths:
        root = pathlib.Path(raw)
        if not root.exists():
            sys.exit(f'找不到 {raw}')
        for p in [root] if root.is_file() else sorted(root.rglob('*')):
            if p.is_file() and p.suffix in EXTS and not SKIP_DIRS & set(p.parts) and (tests or not is_test(p)):
                yield p


def visible(text):
    """去掉注释后含中文的行。/* 前面是字母、引号、* 的不算注释：accept="image/*" 会使其后整段文字被误当作注释。"""
    blank = lambda m: '\n' * m.group(0).count('\n')
    text = re.sub(r'(?<![^\s{(;,}])/\*.*?\*/', blank, text, flags=re.S)
    text = re.sub(r'<!--.*?-->', blank, text, flags=re.S)
    for i, line in enumerate(text.split('\n'), 1):
        line = re.sub(r'(^|[\s;,{}()])//.*$', r'\1', line).strip()
        if CJK.search(line) and not re.match(r'(log\.(Print|Fatal|Panic)|console\.)', line):
            yield i, line


def cmd_scan(a):
    n = 0
    for p in files(a.paths, a.tests):
        for i, line in visible(p.read_text(encoding='utf-8', errors='replace')):
            hits = [(m.group(0), s) for r, s in COLLOQUIAL if (m := r.search(line))]
            if a.flag and not hits:
                continue
            n += 1
            print(f'{p}:{i}: {line[:300]}')
            if a.flag:
                print('    ' + '；'.join(f'「{w}」→ {s}' for w, s in hits))
    print(f'共 {n} 行', file=sys.stderr)


def read_list(path):
    items, cur, old, want = [], None, None, 1
    for n, line in enumerate(pathlib.Path(path).read_text(encoding='utf-8').split('\n'), 1):
        if old is not None and not line.startswith('+ '):
            sys.exit(f'{path}:{n}: 「- 」下一行必须是「+ 」')
        if line.startswith('@ '):
            cur = line[2:].strip()
        elif line.startswith('- '):
            if cur is None:
                sys.exit(f'{path}:{n}: 前面没有「@ 文件」')
            m = re.match(r'- \[(\d+)\] (.*)$', line)
            old, want = (m.group(2), int(m.group(1))) if m else (line[2:], 1)
        elif line.startswith('+ '):
            if not old:
                sys.exit(f'{path}:{n}: 「+ 」前面没有「- 」，或旧文字是空的')
            items.append((cur, old, line[2:], want))
            old = None
        elif line.strip() and not line.startswith('#'):
            sys.exit(f'{path}:{n}：无法识别此行')
    if old is not None:
        sys.exit(f'{path}: 最后一条缺「+ 」')
    return items


def cmd_apply(a):
    root, texts, bad = pathlib.Path(a.root), {}, 0
    items = read_list(a.list)
    for f, old, new, want in items:
        p = root / f
        if p not in texts:
            texts[p] = p.read_bytes().decode('utf-8')   # 按字节读写，不动换行符
        c = texts[p].count(old)
        if c != want:
            bad += 1
            print(f'!! {f}: 出现 {c} 次，应为 {want}：{old[:80]}')
        texts[p] = texts[p].replace(old, new)
    print(f'{len(items)} 条，{len(texts)} 个文件，不符 {bad}')
    if bad:
        sys.exit(1)
    if a.write:
        for p, s in texts.items():
            p.write_bytes(s.encode('utf-8'))
        print('已写入')


def cmd_table(a):
    cell = lambda s: s.replace('|', '\\|').replace('\\n', ' ')
    print('| 编号 | 位置 | 现在 | 改成 |\n|---|---|---|---|')
    for i, (f, old, new, _) in enumerate(read_list(a.list), 1):
        print(f'| {i} | {pathlib.Path(f).name} | {cell(old)} | {cell(new)} |')


def cmd_check(a):
    old, new = pathlib.Path(a.old), pathlib.Path(a.new)
    bare = lambda s: re.sub(r'[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef…·\s]', '', s)
    names = lambda r: {p.relative_to(r) for p in files([r], True)}
    A, B = names(old), names(new)
    bad = len(A ^ B)
    for f in sorted(A ^ B):
        print(f'只有一边有：{f}')
    changed = 0
    for f in sorted(A & B):
        x, y = ((r / f).read_text(encoding='utf-8', errors='replace').split('\n') for r in (old, new))
        if x == y:
            continue
        if len(x) != len(y):
            bad += 1
            print(f'{f}: 行数不同（{len(x)} → {len(y)}）')
            continue
        for i, (p, q) in enumerate(zip(x, y), 1):
            if p != q:
                changed += 1
                if bare(p) != bare(q):
                    bad += 1
                    print(f'{f}:{i}: 除了中文还有别的变化\n  - {p.strip()[:200]}\n  + {q.strip()[:200]}')
    print(f'{changed} 行有改动，需要人工看的 {bad} 处')
    sys.exit(1 if bad else 0)


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sub = ap.add_subparsers(dest='cmd', required=True)
p = sub.add_parser('scan'); p.add_argument('paths', nargs='+'); p.add_argument('--flag', action='store_true'); p.add_argument('--tests', action='store_true'); p.set_defaults(fn=cmd_scan)
p = sub.add_parser('apply'); p.add_argument('list'); p.add_argument('--root', default='.'); p.add_argument('--write', action='store_true'); p.set_defaults(fn=cmd_apply)
p = sub.add_parser('table'); p.add_argument('list'); p.set_defaults(fn=cmd_table)
p = sub.add_parser('check'); p.add_argument('old'); p.add_argument('new'); p.set_defaults(fn=cmd_check)
if __name__ == '__main__':
    a = ap.parse_args()
    a.fn(a)

"""Offline catalogue of Orb toy card readings. Python 3.6+, standard library only."""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GROUPS = ('verified', 'partial', 'unverified')
SOURCES = ('android', 'pm3', 'trace', 'other')
FIELDS = {'name', 'uid', 'edition', 'source', 'issue', 'after_write', 'pages'}
ALL = {'%02X' % n for n in range(45)}
HEADER = ('42 41 4E 44', '41 49 0B 1D', '05 00 08 00')
# Keep labels on one line and safe to show in Markdown.
LABEL = re.compile(r'[\w\u3400-\u9fff .·＋+()（）-]{1,60}')
UID = re.compile('[0-9A-F]{14}')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, '重复 JSON 字段或页号 ' + k)
        result[k] = v
    return result


def serial(pages):
    require(all(k in pages for k in ('00', '01', '02')), '缺少 00、01 或 02 页')
    b = bytes.fromhex(' '.join(pages[k] for k in ('00', '01', '02')))
    require(b[3] == (0x88 ^ b[0] ^ b[1] ^ b[2]) and
            b[8] == (b[4] ^ b[5] ^ b[6] ^ b[7]), 'BCC 与序列号不一致')
    return (b[:3] + b[4:8]).hex().upper()


def validate(record, group):
    require(type(record) is dict and set(record) == FIELDS, '字段不符合样本格式')
    for k in ('name', 'edition'):
        t = record[k]
        require(isinstance(t, str) and LABEL.fullmatch(t) and t == t.strip(), k + ' 格式有误')
    require(record['source'] in SOURCES, '未知的采集方式')
    n = record['issue']
    require(n is None or (type(n) is int and n > 0), 'issue 必须是正整数或 null')
    p = record['pages']
    require(type(p) is dict and set(p) <= ALL, '只接受 00–2C 的页号')
    for k, value in p.items():
        require(isinstance(value, str) and re.fullmatch(r'[0-9A-F]{2}( [0-9A-F]{2}){3}', value),
                '每页应为四个大写十六进制字节，检查 ' + k)
    require(serial(p) == record['uid'], 'UID 与实际读数不符')
    require(tuple(p.get(k) for k in ('04', '05', '06')) == HEADER, '不匹配现有欧布卡头，请单独提交异常报告')
    for k in ('2B', '2C'):
        require(p.get(k, '00 00 00 00') == '00 00 00 00', '请勿上传密码或 PACK 数据')
    after = record['after_write']
    require(isinstance(after, list) and all(type(k) is str and k in p for k in after)
            and len(after) == len(set(after)), '写后回读页必须有实测值且不重复')
    if group == 'verified':
        require(set(p) == ALL, '正式完整区必须包含 45 页')
    if group == 'partial':
        require(set(p) != ALL, '完整记录应归入完整区')


def catalogue():
    groups = {g: {} for g in GROUPS}
    seen = {}
    for g in GROUPS:
        folder = ROOT / 'data' / g
        require(folder.is_dir() and not folder.is_symlink(), '检查目录 ' + str(folder))
        for f in sorted(folder.iterdir()):
            if f.name == 'README.md':
                continue
            require(f.is_file() and not f.is_symlink() and f.suffix == '.json'
                    and f.stat().st_size <= 8192, '非法文件 ' + f.name)
            try:
                r = json.loads(f.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
                validate(r, g)
            except ValueError as e:
                raise ValueError('{} {}'.format(f.name, e)) from e
            k = r['uid']
            require(f.name == k + '.json', '文件名和 UID 不符 ' + f.name)
            require(k not in seen, '重复 UID {} {} {}'.format(k, seen.get(k), g))
            groups[g][k] = r
            seen[k] = g
    return groups


def parse_pages(text):
    pages = {}
    def add(index, value):
        k = '%02X' % index
        v = ' '.join('%02X' % x for x in value)
        require(index < 45 and len(value) == 4, '页超出 00–2C 或字节不足')
        require(k not in pages or pages[k] == v, '重叠页内容冲突 ' + k)
        pages[k] = v

    address = None
    for line in text.splitlines():
        line = line.strip().lstrip('> ').strip()
        if not line or line.startswith('~~~') or line.startswith(chr(96)*3):
            continue
        short = re.fullmatch(r'([0-9a-fA-F]{2})\s+((?:[0-9a-fA-F]{2}[ :\-]+){3}[0-9a-fA-F]{2})', line)
        mobile = re.fullmatch(r'\[\s*((?:[0-9a-fA-F]{2}:){3}[0-9a-fA-F]{2})\s*\]\s*Addr\.\s*(\w\w)\s*:.*', line)
        cmd = re.fullmatch(r'(?:发送字节|Send bytes)\s*[:：]\s*30[: ]([0-9a-fA-F]{2})', line, re.I)
        result = re.fullmatch(r'(?:结果|Result)\s*[:：]\s*([0-9a-fA-F: ]+)', line, re.I)
        if cmd:
            require(address is None, '上一条 READ 没有返回结果')
            address = int(cmd[1], 16)
        elif result:
            require(address is not None, '结果缺少对应的 READ 页号')
            chunk = bytes.fromhex(result[1].replace(':', ' '))
            require(len(chunk) == 16, '一个 READ 响应应为 16 字节')
            for i in range(4):
                add(address+i, chunk[i*4:i*4+4])
            address = None
        elif short or mobile:
            a, v = short.groups() if short else mobile.groups()[::-1]
            add(int(a, 16), bytes.fromhex(v.replace(':', ' ').replace('-', ' ')))
        else:
            raise ValueError('含有不支持的行，请只保留逐页数据或成对的 READ 命令与结果')
    require(address is None, '最后一条 READ 没有返回结果')
    return dict(sorted(pages.items()))


def read_pages(path):
    require(path.stat().st_size <= 65536, '输入文件过大')
    if path.suffix.lower() == '.bin':
        raw = path.read_bytes()
        require(len(raw) == 180, '仅支持不带额外文件头的 180 字节 BIN')
        return {'%02X' % i: ' '.join('%02X' % b for b in raw[i*4:i*4+4]) for i in range(45)}
    return parse_pages(path.read_text(encoding='utf-8-sig'))


def submit(args, groups):
    pages = read_pages(args.path)
    k = serial(pages)
    r = dict(name=args.name, uid=k, edition=args.edition, source=args.source,
             issue=args.issue, after_write=args.after_write, pages=pages)
    validate(r, 'unverified')
    for group in groups:
        require(k not in groups[group], '已收录在 {}，补充或更正请走 Issue'.format(group))
    f = ROOT / 'data' / 'unverified' / (k + '.json')
    with f.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(r, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print('待核对', f.relative_to(ROOT), len(pages), '页')


def index(groups):
    names = defaultdict(lambda: [[], []])
    for i, group in enumerate(('verified', 'partial')):
        for k, record in groups[group].items():
            names[record['name']][i].append('[{}](data/{}/{}.json)'.format(k, group, k))
    lines = ['# 已核对样本索引', '',
             '{} 个角色 · {} 份完整读数 · {} 份部分记录'.format(
                 len(names), len(groups['verified']), len(groups['partial'])),
             '', '点击 UID 查看实际页。社区[待验证区](data/unverified/)单独保存，不计入这里。', '',
             '| 角色 | 完整读数 | 部分记录 |', '|---|---|---|']
    for name, entries in sorted(names.items()):
        lines.append('| {} | {} | {} |'.format(name, *['<br>'.join(col) or '—' for col in entries]))
    return '\n'.join(lines) + '\n'


def promote(k, groups):
    require(k in groups['unverified'], '待验证区没有此 UID')
    r = groups['unverified'][k]
    group = 'verified' if set(r['pages']) == ALL else 'partial'
    validate(r, group)
    src = ROOT / 'data' / 'unverified' / (k + '.json')
    dest = ROOT / 'data' / group / src.name
    require(not dest.exists(), '目标文件已存在')
    src.rename(dest)
    print('已移入', dest.relative_to(ROOT))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest='command')
    subs.add_parser('check', help='检查全部记录及正式索引')
    subs.add_parser('index', help='重新生成正式索引')
    s = subs.add_parser('submit', help='只向待验证区添加一份样本')
    s.add_argument('path', type=Path)
    s.add_argument('--name', required=True)
    s.add_argument('--edition', default='未知')
    s.add_argument('--source', choices=SOURCES, default='other')
    s.add_argument('--issue', type=int)
    s.add_argument('--after-write', nargs='+', default=[])
    p = subs.add_parser('promote', help='维护者确认已人工核对后移入正式区')
    p.add_argument('uid')
    p.add_argument('--reviewed', action='store_true', required=True)
    args = cli.parse_args()
    groups = catalogue()
    if args.command == 'submit':
        submit(args, groups)
        return
    if args.command == 'promote':
        promote(args.uid.upper(), groups)
        groups = catalogue()
    path = ROOT / 'CATALOG.md'
    if args.command in ('promote', 'index'):
        with path.open('w', encoding='utf-8', newline='\n') as f:
            f.write(index(groups))
    else:
        require(path.read_text(encoding='utf-8') == index(groups), '请运行 python cards.py index 更新索引')
    print('OK', '  '.join('{}={}'.format(g, len(groups[g])) for g in GROUPS))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as err:
        sys.exit(str(err))

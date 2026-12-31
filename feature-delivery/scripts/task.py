#!/usr/bin/env python3
"""Create an isolated task and report work without writing to the target repo."""
import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / 'assets'
STATES = ('未开始', '开发中', '测试中', '待验收', '阻塞')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def write(path, data):
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False, encoding='utf8') as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write('\n')
    Path(out.name).replace(path)


def init(args):
    def git(*cmd):
        return subprocess.check_output(['git', '--no-optional-locks', *cmd], cwd=args.repo, text=True).strip()

    repo = Path(git('rev-parse', '--show-toplevel')).resolve()
    branch = git('branch', '--show-current')
    if not branch:
        raise ValueError('请选择有分支的 Git 工作区')
    base = git('rev-parse', '--verify', '--end-of-options', args.base + '^{commit}')
    folder = args.task.resolve()
    if folder == repo or repo in folder.parents:
        raise ValueError('任务目录请放在仓库外，避免看板跟踪自身文件')
    config = read(ASSETS/'dashboard.json')
    config.update(repo=str(repo), project=repo.name, title=args.title, branch=branch, base=base)
    folder.mkdir(parents=True, exist_ok=False)
    write(folder/'dashboard.json', config)
    for name in ['design.md', 'plan.md']:
        shutil.copyfile(ASSETS/name, folder/name)
    for name in ['progress.json', 'file-notes.json']:
        write(folder/name, {})
    print(folder, branch, base)
    if git('status', '--porcelain'):
        print('提示：工作区已有改动，也会出现在看板中。请核对范围。')


def load_plan(folder, config):
    stages = [s['id'] for s in config['stages']]
    if not stages or len(set(stages)) != len(stages):
        raise ValueError('阶段 ID 不能为空或重复')
    result = {key: [] for key in stages}
    seen = set()
    for line in (folder/'plan.md').read_text(encoding='utf8').splitlines():
        if not re.match(r'^- \[[ xX]\]', line):
            continue
        match = re.fullmatch(r'- \[([ xX])\] (([a-z][a-z0-9_-]*)\.\d+) (.+)', line)
        if not match or match[3] not in result or match[2] in seen:
            raise ValueError('检查任务编号和阶段 ID，格式如 - [ ] core.1 描述')
        seen.add(match[2])
        result[match[3]].append(dict(done=match[1]!=' ', text=match[2]+' '+match[4]))
    if not all(result.values()):
        raise ValueError('plan.md 每个阶段至少需要一个任务')
    return result


def validate(folder):
    cfg = read(folder/'dashboard.json')
    ids = [m['id'] for m in cfg['modules']]
    if not ids or len(ids)!=len(set(ids)) or 'other' in ids:
        raise ValueError('模块 ID 需要唯一，other 为保留值')
    if not isinstance(cfg['paths'],list) or not cfg['paths']:
        raise ValueError('paths 必须是非空列表')
    for flow in cfg['flows']:
        if not flow['modules'] or set(flow['modules'])-set(ids):
            raise ValueError('架构图引用了未知模块或空流程')
    for pattern in [m['match'] for m in cfg['modules']] + [p for s in cfg['stages'] for p in s['parts'].values()]:
        re.compile(pattern)
    return cfg, load_plan(folder, cfg)


def main():
    cli = argparse.ArgumentParser()
    commands = cli.add_subparsers(dest='cmd', required=True)
    for name in ['init','check','status','note']:
        parser = commands.add_parser(name)
        parser.add_argument('task', type=Path)
        if name=='init':
            parser.add_argument('--repo', required=True, type=Path)
            parser.add_argument('--title', required=True)
            parser.add_argument('--base', default='HEAD')
        if name=='status':
            parser.add_argument('stage')
            parser.add_argument('state', choices=STATES)
            parser.add_argument('message')
        if name=='note':
            parser.add_argument('path')
            parser.add_argument('role')
            parser.add_argument('change')
    args = cli.parse_args()
    if args.cmd=='init':
        return init(args)
    cfg, plan = validate(args.task)
    if args.cmd=='check':
        print(cfg['title'], {k:len(v) for k,v in plan.items()})
        return
    if args.cmd=='status':
        if args.stage not in plan:
            cli.error('阶段不存在')
        if args.state=='待验收' and not all(t['done'] for t in plan[args.stage]):
            cli.error('该阶段仍有未勾选任务')
        path = args.task/'progress.json'
        data = read(path)
        data[args.stage] = dict(state=args.state, message=args.message)
    else:
        path = args.task/'file-notes.json'
        data = read(path)
        data[args.path] = [args.role,args.change]
    write(path,data)


if __name__=='__main__':
    main()

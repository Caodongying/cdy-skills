#!/usr/bin/env python3
import argparse, hashlib, json, subprocess, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from task import ASSETS, validate, load_plan, read

page = ASSETS/'board.html'
def git(*args):
    return subprocess.check_output(['git','--no-optional-locks',*args],cwd=root,timeout=6).decode(errors='replace')


cache = {}

def file_info(name, path, info):
    signature = (info.st_mode, info.st_mtime_ns, info.st_size, info.st_ctime_ns)
    cached = cache.get(name)
    if cached and cached[0] == signature:
        return cached[1]
    data = None
    if not path.is_symlink() and path.is_file() and info.st_size <= 4_000_000:
        data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest() if data is not None else str(signature)
    count = None
    if data is not None and b'\0' not in data:
        count = data.count(b'\n') + int(bool(data) and not data.endswith(b'\n'))
    result = (str(info.st_mode) + ':' + digest, count)
    cache[name] = (signature, result)
    return result

def pending_files():
    # Compare both index and working tree, including staged changes reverted on disk.
    result = {}
    for flag, label in [(['--cached'], '已暂存'), ([], '未暂存')]:
        names = git('diff', *flag, '--no-renames', '--name-only', '-z', '--', *paths)
        for name in names.split('\0'):
            if name:
                result[name] = '部分暂存' if name in result else label
    return result

def snapshot():
    if config != read(folder/'dashboard.json'):
        return {'error':'配置已修改，请重启此任务的看板'}
    notes = read(folder/'file-notes.json')
    progress = read(folder/'progress.json')
    plan = load_plan(folder, config)
    current = git('branch','--show-current').strip()
    if current != branch:
        return {'error':'分支已切换，暂停跟踪。请切回 ' + branch}
    tracked = git('diff','--no-ext-diff','--no-textconv','--no-renames','--numstat','-z',base,'--',*paths)
    stats = {}
    for line in tracked.split('\0'):
        if line:
            plus,minus,name = line.split('\t',2)
            stats[name] = [int(plus),int(minus)] if plus.isdigit() else [None,None]
    new = set(git('ls-files','--others','--exclude-standard','-z','--',*paths).split('\0')) - {''}
    pending = pending_files()
    pending.update(dict.fromkeys(new, '新增'))
    records, versions, descriptions = [], {}, {}
    for name in sorted(set(stats) | pending.keys()):
        path = root/name
        try:
            info = path.lstat()
            edited = info.st_mtime_ns
            versions[name], count = file_info(name, path, info)
            if name in new:
                stats[name] = [count,0 if count is not None else None]
        except FileNotFoundError:
            if name in new:
                continue
            edited = 0
            versions[name] = 'deleted'
        stats.setdefault(name, [0,0])
        if name in notes:
            descriptions[name] = notes[name]
        records.append([name,str(edited)])
    return {'files': records, 'stats': stats, 'versions': versions, 'pending': pending,
            'progress':progress, 'plan':plan, 'notes': descriptions, 'head': git('rev-parse','--short','HEAD').strip()}

class Board(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(4)
    def log_message(self,*args): pass
    def do_GET(self):
        if self.headers.get('Host') != host or self.headers.get('Sec-Fetch-Site') == 'cross-site' and self.path != '/':
            return self.send_error(403)
        if self.path == '/':
            body,kind = html,'text/html'
        elif self.path == '/state':
            try: data = snapshot()
            except ValueError as exc: data = {'error':str(exc)}
            except Exception: data = {'error':'Git 暂时不可用，正在重试'}
            body,kind = json.dumps(data).encode(),'application/json'
        else: return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',kind+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('task', type=Path)
    parser.add_argument('--quiet', action='store_true')
    parser.add_argument('--port', type=int)
    args = parser.parse_args()
    folder = args.task.resolve()
    config, _ = validate(folder)
    root = Path(config['repo'])
    branch, base, paths = (config[k] for k in ('branch','base','paths'))
    if not root.is_absolute() or not branch or not base.isalnum():
        parser.error('检查 repo、branch 和 base')
    if Path(git('rev-parse','--show-toplevel').strip()).resolve() != root.resolve():
        parser.error('repo 必须指向 Git 工作区根目录')
    git('rev-parse','--verify',base+'^{commit}')
    uid = hashlib.sha256(str((folder,root,branch,base)).encode()).hexdigest()
    port = args.port if args.port is not None else 21000+int(uid[:6],16)%24000
    payload = json.dumps(dict(config, uid=uid)).replace('<',r'\u003c')
    html = page.read_text(encoding='utf8').replace('__CONFIG__',payload).encode()
    try:
        server = ThreadingHTTPServer(('127.0.0.1',port),Board)
    except OSError as exc:
        parser.error(f'{exc}。复用已启动的看板或用 --port 指定其他端口')
    host = '127.0.0.1:%d' % server.server_port
    url = 'http://' + host + '/'
    print(url,'按 Ctrl+C 停止',flush=True)
    if not args.quiet: webbrowser.open(url)
    try: server.serve_forever()
    except KeyboardInterrupt: pass

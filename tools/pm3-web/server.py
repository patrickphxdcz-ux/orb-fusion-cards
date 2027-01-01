"""Local Orb PM3 launch console. Run from PM3-Web.cmd in a dedicated terminal."""
import ctypes, json, os, re, secrets, subprocess, threading, time, webbrowser, winreg
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = Path(__file__).resolve().parent
CLIENT = Path(os.environ.get('ORB_PM3_CLIENT') or HERE.parent / 'pm3-easy' / 'client').resolve()
EXE = CLIENT / 'proxmark3.exe'
TOKEN = secrets.token_hex(24)
lock = threading.RLock()
state = dict(stage='idle', lines=[], port='', uid='', frames=[], session='')
ACTIVE = {'loading','starting','running','stopping','trace'}

def ports():
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DEVICEMAP\SERIALCOMM') as key:
            names = [winreg.EnumValue(key,i)[1].upper() for i in range(winreg.QueryInfoKey(key)[1])]
        return sorted({n for n in names if re.fullmatch(r'COM[0-9]+',n)}, key=lambda n:int(n[3:]))
    except FileNotFoundError:
        return []

def dump(raw):
    return bytes.fromhex('00 04 04 02 01 00 0F 03 00 00 00 2C') + bytes(44) + raw

def verified(lines,raw):
    text='\n'.join(lines)
    pages=re.findall(r'/0x([0-9A-F]{2})\s*\|\s*((?:[0-9A-F]{2}\s+){4})\|', text,re.I)
    return ('Loaded 236 bytes' in text and not re.search(r'\[!!\]|failed to',text,re.I)
            and [int(p,16) for p,_ in pages]==list(range(45))
            and bytes.fromhex(' '.join(v for _,v in pages))==raw)

def log(line):
    with lock:
        state['lines'].append(line)
        if 'Press pm3 button' in line and state['stage']!='stopping':
            state['stage']='running'
        if 'pm3 --> trace list' in line or 'Emulator stopped' in line:
            state['stage']='trace'
        fields=[v.strip() for v in line.split('|')]
        if len(fields)>=6 and fields[2] in ('Rdr','Tag') and fields[0].isdigit():
            state['frames'].append(fields[:6])

def enter():
    # PM3 polls console keyboard events. Keep the launcher's console input inherited.
    from ctypes import wintypes as w
    class Key(ctypes.Structure):
        _fields_=[('down',w.BOOL),('repeat',w.WORD),('vk',w.WORD),('scan',w.WORD),
                  ('char',w.WCHAR),('mods',w.DWORD)]
    class Record(ctypes.Structure):
        _fields_=[('kind',w.WORD),('key',Key)]
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetStdHandle.restype=w.HANDLE
    handle=kernel.GetStdHandle(-10)
    events=(Record*2)(*[Record(1, Key(d,1,13,28,'\r',0)) for d in (1,0)])
    count=w.DWORD()
    return kernel.WriteConsoleInputW(w.HANDLE(handle),events,2,ctypes.byref(count)) and count.value==2

def execute(port,command,timeout=None):
    with subprocess.Popen([str(EXE),'-p',port,'-c',command],cwd=CLIENT,
                          stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as proc:
        timer=threading.Timer(timeout,proc.kill) if timeout else None
        if timer: timer.start()
        try:
            for line in proc.stdout:
                log(re.sub(r'\x1b\[[0-9;]*[a-zA-Z]','',line.decode('utf8','replace').rstrip()))
            if proc.wait()!=0:
                raise RuntimeError('PM3 客户端异常退出，请检查串口占用和 USB 连接。')
        finally:
            if timer: timer.cancel()

def run(raw,port):
    path=CLIENT/('orb-web-'+secrets.token_hex(12)+'.bin')
    result='error'
    try:
        path.write_bytes(dump(raw))
        log('正在加载模拟内存并回读 45 页…')
        execute(port,f'hf mfu eload -f {path.name}; hf mfu eview',30)
        if not verified(state['lines'],raw):
            raise RuntimeError('加载报错或回读不一致，已取消模拟。请检查设备并重试。')
        log('45 页核对通过，等待 PM3 就绪。')
        with lock: state['stage']='starting'
        execute(port,'hf mfu sim -t 7 -v; trace list -t 14a')
        if not any('Press pm3 button' in line for line in state['lines']):
            raise RuntimeError('客户端没有返回模拟就绪提示。')
        if not state['frames']:
            log('未解析到通信帧，请检查原始日志。')
        result='done'
    except Exception as exc:
        log(str(exc))
    finally:
        try: path.unlink(missing_ok=True)
        except OSError: log('未能清理临时文件 '+path.name)
        with lock: state['stage']=result

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass

    def send(self,value,status=200,html=False):
        data=value.encode() if html else json.dumps(value,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        return (self.headers.get('Host')==HOST and self.headers.get('Origin',URL)==URL
                and self.headers.get('X-Orb')==TOKEN)

    def do_GET(self):
        if self.path=='/' and self.headers.get('Host')==HOST:
            return self.send((HERE/'index.html').read_text(encoding='utf-8-sig').replace('__TOKEN__',TOKEN),html=True)
        if not self.allowed(): return self.send('请刷新网页',403)
        if self.path=='/ports': return self.send(ports())
        if self.path=='/state':
            with lock: snapshot={**state,'lines':state['lines'][:],'frames':state['frames'][:]}
            return self.send(snapshot)
        self.send('未知地址',404)

    def do_POST(self):
        if not self.allowed(): return self.send('请刷新网页',403)
        if self.path=='/stop':
            with lock:
                if state['stage'] not in ('starting','running','stopping') or self.headers.get('X-Session')!=state['session']:
                    return self.send('当前没有可停止的模拟',409)
                if not enter(): return self.send('请短按 PM3 按钮结束模拟',409)
                state['stage']='stopping'
            return self.send(True)
        if self.path!='/start' or self.headers.get('Content-Length')!='180':
            return self.send('仅支持 180 字节原始 BIN',400)
        port=self.headers.get('X-Port','')
        if port not in ports(): return self.send('串口不存在，请刷新',400)
        self.connection.settimeout(5)
        raw=self.rfile.read(180)
        if len(raw)!=180: return self.send('文件不完整',400)
        with lock:
            if state['stage'] in ACTIVE: return self.send('已有任务运行中',409)
            state.update(stage='loading',lines=[],port=port,uid=(raw[:3]+raw[4:8]).hex().upper(),
                         frames=[],session=secrets.token_hex(12))
            threading.Thread(target=run,args=(raw,port),daemon=True).start()
        self.send(True)

if __name__=='__main__':
    if not EXE.is_file(): raise SystemExit(f'Missing {EXE}. Set ORB_PM3_CLIENT to the client directory.')
    libs=str(CLIENT/'libs')+'\\'
    os.environ.update(HOME=str(CLIENT)+'\\',QT_PLUGIN_PATH=libs,QT_QPA_PLATFORM_PLUGIN_PATH=libs,
                      PATH=libs+';'+libs+'shell;'+os.environ['PATH'],MSYSTEM='MINGW64')
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        HOST='127.0.0.1:'+str(server.server_port)
        URL='http://'+HOST
        print('PM3 Web   '+URL+'   Keep this window open. Stop simulation before closing.',flush=True)
        webbrowser.open(URL)
        server.serve_forever()

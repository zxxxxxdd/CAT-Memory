"""Unprivileged worker: pipes are its only input/output after startup; no harness import."""
import json
import os
from pathlib import Path
import sys
from .core import Entrant


def policy(event,args):
    if event in ('os.listdir','os.scandir'):
        target=args[0] if args else None
        if not isinstance(target,(str,bytes,os.PathLike)) or not any(Path(os.fsdecode(target)).resolve().is_relative_to(root) for root in ROOTS):
            raise PermissionError('non-code directory access denied')
    if event=='open':
        target,_,flags=args
        if not isinstance(target,(str,bytes,os.PathLike)) or flags & (os.O_CREAT|os.O_TRUNC|os.O_WRONLY|os.O_RDWR|os.O_APPEND):
            raise PermissionError('entrant file access denied')
        f=Path(os.fsdecode(target)).resolve()
        if f in CALENDARS: return
        if f.suffix.lower() not in ('.py','.pyc','.pyd','.so') or not any(f.is_relative_to(root) for root in ROOTS):
            raise PermissionError('non-code file access denied')
    if event.startswith(('socket.','subprocess.','ctypes.','os.spawn','os.exec','os.posix_spawn','winreg.')) or event in MUTATIONS:
        raise PermissionError('entrant external capability denied')


ROOTS=(Path(__file__).resolve().parents[1],Path(os.__file__).resolve().parent)
CALENDARS={ROOTS[0]/'engine'/'whale_reader'/'lunar.csv',ROOTS[0]/'engine'/'xj_continuity'/'_core'/'lunar.csv'}
MUTATIONS={'os.chdir','os.fchdir','os.system','os.remove','os.unlink','os.rmdir','os.rename','os.mkdir','os.chmod',
           'os.chown','os.truncate','os.link','os.symlink','os.utime','os.putenv','os.unsetenv',
           'os.startfile','shutil.copyfile','tempfile.mkstemp','tempfile.mkdtemp'}


def send(z):
    sys.stdout.write(json.dumps(z,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n')
    sys.stdout.flush()


def read():
    s=sys.stdin.readline(8_000_000)
    if not s:return None
    if not s.endswith('\n'):raise ValueError('oversized frame')
    return json.loads(s)


def remote(kind,args):
    send({'call':kind,'args':args})
    m=read()
    if type(m) is not dict or set(m)!={'result'}:raise ValueError('missing gateway response')
    return m['result']


def main():
    sys.addaudithook(policy)
    obj=Entrant(remote)
    send({'ready':1})
    methods={'mark':obj.mark,'begin_tail':obj.begin_tail,'rewind':obj.rewind,'ingest':obj.ingest,'retrieve':obj.retrieve}
    while True:
        msg=read()
        if msg is None:return
        try:
            if set(msg)!={'op','args'} or type(msg['args']) is not list or msg['op'] not in methods:
                raise ValueError('bad event')
            send({'done':methods[msg['op']](*msg['args'])})
        except Exception as e:
            # Do not spill an evaluated question or a provider response to stdout/stderr.
            send({'error':type(e).__name__})
            return

if __name__=='__main__':
    main()

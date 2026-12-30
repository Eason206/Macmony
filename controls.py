"""Local button transport. No network listeners and no arbitrary monitor commands."""
import json
import os
import socket
import time

BUTTONS = {
    'volumeUp': ['volumeup'], 'volumeDown': ['volumedown'], 'power': ['power'],
    'home': ['ac_home'], 'recent': ['alt', 'tab'], 'back': ['ac_back']
}


def exchange(stream, command, args=None):
    request={'execute':command}
    if args is not None:
        request['arguments']=args
    stream.write(json.dumps(request).encode()+b'\n')
    stream.flush()
    while True:
        raw=stream.readline(65536)
        if not raw:
            raise ConnectionError('QEMU 已断开')
        obj=json.loads(raw)
        if 'error' in obj:
            raise ValueError(obj['error']['desc'])
        if 'return' in obj:
            return obj['return']


def forward(path, source, recovery, desktop=False):
    try:
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(3)
            for i in range(100):
                try:
                    conn.connect(str(path))
                    break
                except (FileNotFoundError,ConnectionRefusedError):
                    time.sleep(.05)
            else:
                raise ConnectionError('未连接到虚拟机')
            with conn.makefile('rwb') as stream:
                if 'QMP' not in json.loads(stream.readline(65536)):
                    raise ValueError('QMP 握手失败')
                exchange(stream,'qmp_capabilities')
                print('@controls ready',flush=True)
                pending=b''
                while True:
                    raw=os.read(source,256)
                    if not raw:break
                    lines=(pending+raw).split(b'\n')
                    pending=lines.pop()
                    if len(pending)>64:raise ValueError('无效输入长度')
                    for line in lines:
                        key=line.decode('ascii')
                        try:
                            dispatch(stream,key,recovery,desktop)
                        except ValueError as error:
                            print('@inputError '+str(error),flush=True)
    except (OSError,ValueError) as error:
        print('@controls error '+str(error),flush=True)


def dispatch(stream,key,recovery,desktop=False):
    if desktop and key in ('home','recent'):
        task_switcher=key=='recent'
        key='drag 16384 32650 16384 20850 220' if task_switcher else 'drag 16384 32650 16384 18500 145'
    else:
        task_switcher=False
    if key.startswith('drag ') and not recovery:
        _,x0,y0,x1,y1,delay=key.split()
        points=list(map(int,[x0,y0,x1,y1]))
        if not all(0<=v<=32767 for v in points):raise ValueError('坐标超出屏幕')
        x0,y0,x1,y1=points
        duration=max(.12,min(.8,int(delay)/1000))
        steps=max(6,round(duration*45))
        def move(x,y):
            exchange(stream,'input-send-event',{'events':[
                {'type':'abs','data':{'axis':'x','value':x}},
                {'type':'abs','data':{'axis':'y','value':y}}]})
        def button(down):
            exchange(stream,'input-send-event',{'events':[
                {'type':'btn','data':{'button':'left','down':down}}]})
        move(x0,y0)
        button(True)
        try:
            for i in range(1,steps+1):
                time.sleep(duration/steps)
                move(x0+(x1-x0)*i//steps,y0+(y1-y0)*i//steps)
            if task_switcher:time.sleep(.65)
        finally:
            button(False)
        return
    if key.startswith('tap '):
        _,xs,ys=key.split()
        x,y=int(xs),int(ys)
        if not (0<=x<=32767 and 0<=y<=32767):
            raise ValueError('坐标超出屏幕')
        event=lambda data: exchange(stream,'input-send-event',{'events':data})
        event([{'type':'abs','data':{'axis':a,'value':v}} for a,v in [('x',x),('y',y)]])
        for down in (True,False):
            event([{'type':'btn','data':{'button':'left','down':down}}])
            if down:time.sleep(.16)
        return
    if key not in BUTTONS or (recovery and key in ('home','recent')):
        raise ValueError('当前模式不支持该按键')
    codes=[{'type':'qcode','data':code} for code in BUTTONS[key]]
    exchange(stream,'send-key',{'keys':codes,'hold-time':180})
    print('@pressed '+key,flush=True)
    time.sleep(.21)

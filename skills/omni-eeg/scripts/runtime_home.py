"""Local quality template owned by the generated application, no Runtime UI."""
import html, os, secrets, subprocess, sys, time, webbrowser
from linked_view import HOST, Local, Page, sources, MAPPING_CSS, MAPPING_JS, TTL, Pipe, require
from runtime_loader import ensure, verify_host
from runtime_probe import link_args, link_env

def launch(folder,render):
    root,_=ensure()
    exe=verify_host()
    name=(folder/'app-name.txt').read_text(encoding='utf-8').strip()
    page=(folder/'runtime_app.html').read_text(encoding='utf-8')
    import eeg_input
    spec=eeg_input.load(folder/'eeg-input.json')
    names=[site.upper() for group in spec['regions'] for site in group['sites']]
    opts=dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name=='nt' else {}
    with Local((HOST,0),Page) as s,subprocess.Popen(
        link_args(exe,root),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
        cwd=root,env=link_env(),close_fds=True,**opts) as child:
        s.child=child
        s.call=Pipe(child).send
        s.timeout=.4
        s.key=secrets.token_bytes(32)
        s.ticket=secrets.token_urlsafe(32)
        s.authority=HOST+':'+str(s.server_port)
        s.page=page.replace('@mappingCSS',MAPPING_CSS).replace('@mappingJS',MAPPING_JS).replace('@APP',html.escape(name))
        s.demand=(dict(mode='quality',kind='sites',names=names,minHz=spec['min_hz'],
                       reference=spec['reference'] or 'device') if names else None)
        s.render=render
        try:
            s.identity=s.call('health')
            require(s.identity['devices']==0,'应用必须有独立的会话')
            s.sources=sources(s.call)
            s.deadline=time.monotonic()+TTL
            url='http://'+s.authority+'/#'+s.ticket
            if '--no-browser' in sys.argv:print(url,flush=True)
            elif not webbrowser.open(url):raise SystemExit('无法打开默认浏览器，请检查系统设置。')
            while time.monotonic()<s.deadline and child.poll() is None:
                s.handle_request()
        finally:
            child.stdin.close()
            try:child.wait(4)
            except subprocess.TimeoutExpired:child.kill()

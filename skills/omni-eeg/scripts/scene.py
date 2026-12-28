"""Bounded scene IR. Author source never runs, even at build time."""
import ast,json,math,re,xml.etree.ElementTree as ET
import sys
from pathlib import Path
if __name__=="__main__":sys.path.insert(0,str(Path(__file__).resolve().parent))
from runtime_apps import require as need

SCHEMA='omni.scene.v1'
PROTO=['omni.ready.v1','omni.frame.v1','omni.finish.v1']
FIELDS={'schema','protocol','players','background','state','layers','score','finish'}
OPS={ast.Add:'+',ast.Sub:'-',ast.Mult:'*',ast.Div:'/',ast.Mod:'%',ast.Gt:'>',ast.Lt:'<',ast.GtE:'>=',ast.LtE:'<=',ast.Eq:'=='}
UNARY=('sin','cos','abs','floor')
BINARY=tuple(OPS.values())+('min','max')
def valid(p):
    def check(x):need(x,'场景格式、表达式或资源预算不合规')
    check(type(p)==dict and set(p)==FIELDS and p['schema']==SCHEMA and p['protocol']==PROTO and type(p['players'])==int and p['players']==1)
    def color(x):check(isinstance(x,str) and re.fullmatch('#[0-9a-fA-F]{6}',x))
    color(p['background'])
    check(type(p['state'])==list and len(p['state'])<=32 and type(p['layers'])==list and 1<=len(p['layers'])<=96)
    refs=['dt','time','value','edge']+['s'+str(i) for i in range(len(p['state']))]
    budget=2048
    def expr(x,d=0):
        nonlocal budget
        budget-=1
        check(budget>=0 and d<=16)
        if type(x) in (int,float):check(abs(x)<=1000000)
        elif type(x)==str:check(x in refs)
        else:
            check(type(x)==list and 2<=len(x)<=4 and type(x[0])==str and x[0] in {2:UNARY,3:BINARY,4:('select',)}[len(x)])
            for child in x[1:]:expr(child,d+1)
    for x in p['state']+[p['score'],p['finish']]:expr(x)
    for layer in p['layers']:
        check(type(layer)==list and len(layer)==7 and layer[0] in ('rect','circle','text'))
        color(layer[1])
        check(isinstance(layer[2],str) and len(layer[2])<=60 and not re.search(r'[<>\x00-\x1f]|://',layer[2]))
        for x in layer[3:]:expr(x)
    return p

def expression(text):
    # Parse only the common arithmetic subset. No eval, imports or attribute access.
    need(len(text)<=512,'表达式过长')
    def emit(n):
        if isinstance(n,ast.Name):return n.id
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):return n.value
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return ['-',0,emit(n.operand)]
        if isinstance(n,ast.BinOp) and type(n.op) in OPS:return [OPS[type(n.op)],emit(n.left),emit(n.right)]
        if isinstance(n,ast.Compare) and len(n.ops)==1 and type(n.ops[0]) in OPS:return [OPS[type(n.ops[0])],emit(n.left),emit(n.comparators[0])]
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and not n.keywords:return [n.func.id]+[emit(x) for x in n.args]
        raise ValueError('仅允许数值表达式')
    return emit(ast.parse(text.strip(),mode='eval').body)

def compile_scene(source):
    need(len(source)<=32768 and '<!' not in source and '<?' not in source,'不允许外部或文档声明')
    root=ET.fromstring(source)
    need(root.tag=='main' and set(root.attrib)=={'style'} and not (root.text or '').strip(),'需要 main 与背景色')
    def style(node,k):
        a,b=node.attrib['style'].strip().rstrip(';').split(':')
        need(a.strip()==k,'样式只接受指定颜色')
        return b.strip()
    p=dict(schema=SCHEMA,players=1,protocol=PROTO,background=style(root,'background'),state=[],layers=[])
    for el in root:
        need(not len(el) and not (el.tail or '').strip(),'不支持嵌套元素')
        if el.tag=='script':
            need(not el.attrib and 'score' not in p,'只允许一个内联表达式区')
            for line in (el.text or '').split(';'):
                if not line.strip():continue
                name,exp=line.split('=',1)
                name=name.strip()
                if name=='s'+str(len(p['state'])):p['state'].append(expression(exp))
                else:
                    need(name in ('score','finish') and name not in p,'变量须从 s0 连续声明')
                    p[name]=expression(exp)
        else:
            need(el.tag in ('div','span') and set(el.attrib)=={'class','style','x','y','w','h'},'仅支持图层元素')
            p['layers'].append([el.attrib['class'],style(el,'color'),el.text or '']+[expression(el.attrib[k]) for k in ('x','y','w','h')])
    return valid(p)
if __name__=='__main__':
    import sys
    from pathlib import Path
    src,dst=map(Path,sys.argv[1:])
    obj=compile_scene(src.read_text(encoding='utf8'))
    (dst/'index.html').write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':')),encoding='utf8')

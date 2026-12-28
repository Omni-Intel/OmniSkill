"""One HTTPS origin. No redirects, cookies, persisted credentials or remote commands."""
import os,re,ssl,http.client,json,secrets,urllib.parse
def origin(value):
    if not re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?/?',value):raise ValueError('请输入完整的 HTTPS 官网地址，不含路径')
    u=urllib.parse.urlsplit(value)
    if not u.hostname or u.port==0:raise ValueError('地址无效')
    return 'https://'+u.netloc.lower()
DEFAULT=''
server=DEFAULT
if os.getenv('OMNI_QA_CA'):
    server=origin(os.environ['OMNI_SERVER'])
    if urllib.parse.urlsplit(server).hostname not in ('localhost','127.0.0.1'):raise ValueError('QA 仅限回环')
def call(sid,data,csrf='',endpoint=None):
    if not os.getenv('OMNI_QA_CA'):raise ValueError('试用候选仅支持本地验证')
    u=urllib.parse.urlsplit(origin(endpoint or server))
    ca=os.getenv('OMNI_QA_CA')
    if ca and u.hostname not in ('localhost','127.0.0.1'):raise ValueError('测试 CA 仅限回环')
    ctx=ssl.create_default_context(cafile=ca)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    h=http.client.HTTPSConnection(u.hostname,u.port or 443,context=ctx,timeout=15)
    headers={'X-Omni-API':'1','Content-Type':'application/json','X-Omni-Client':'native-v1','X-CSRF':csrf,'X-Request-ID':secrets.token_hex(16)}
    if sid:headers['Authorization']='Bearer '+sid
    try:
        h.request('POST','/api',json.dumps(data).encode(),headers)
        res=h.getresponse()
        if res.getheader("X-Omni-API","1")!="1":raise ValueError("OmniCloud API 版本不兼容")
        if res.status not in (200,400,401,403,409,429) or res.headers.get_content_type()!='application/json':raise ValueError('服务器响应异常')
        result=json.loads(res.read(16000000))
        return dict(status=res.status,session=result.pop('_session',None),data=result)
    finally:h.close()

"""One HTTPS origin. No redirects, cookies, persisted credentials or remote commands."""
import os,ssl,http.client,json,secrets,sys,urllib.parse
DEFAULT='https://wave-test.aicompare.club'
SESSION='55219caf172146df42ac8060acd568d0'
def origin(value):
    if value not in (DEFAULT,DEFAULT+'/'):
        raise ValueError('本次隔离联测只允许连接 '+DEFAULT)
    return DEFAULT
server=origin(os.getenv('OMNI_SERVER',DEFAULT))
def check_session(response):
    if response.getheader('X-Wave-Session')!=SESSION:
        raise ValueError('联测会话不匹配，请确认服务版本')
def call(sid,data,csrf='',endpoint=None):
    if not SESSION:raise ValueError('本地安装候选暂未绑定已审核后台，已停止联网')
    origin(os.getenv('OMNI_SERVER',DEFAULT))
    u=urllib.parse.urlsplit(origin(server if endpoint is None else endpoint))
    if any(k in os.environ for k in ('OMNI_QA_CA','SSL_CERT_FILE','SSL_CERT_DIR','SSLKEYLOGFILE','REQUESTS_CA_BUNDLE','CURL_CA_BUNDLE')):
        raise ValueError('联测禁止自定义证书与密钥日志')
    ctx=ssl.create_default_context()
    # The official macOS interpreter can have an empty OpenSSL root store.
    # Use the same platform CA bundle as the verified provisioning helper.
    if sys.platform=='darwin' and os.path.isfile('/etc/ssl/cert.pem'):
        ctx.load_verify_locations('/etc/ssl/cert.pem')
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    h=http.client.HTTPSConnection(u.hostname,u.port or 443,context=ctx,timeout=15)
    headers={'X-Omni-API':'1','Content-Type':'application/json','X-Omni-Client':'native-v1','X-CSRF':csrf,'X-Request-ID':secrets.token_hex(16)}
    if sid:headers['Authorization']='Bearer '+sid
    try:
        h.request('GET','/health')
        health=h.getresponse()
        if health.status!=200:raise ValueError('域名联测服务尚未就绪')
        check_session(health)
        if len(health.read(65537))>65536:raise ValueError('联测健康响应异常')
        h.request('POST','/api',json.dumps(data).encode(),headers)
        res=h.getresponse()
        check_session(res)
        if res.getheader("X-Omni-API","1")!="1":raise ValueError("OmniCloud API 版本不兼容")
        if res.status not in (200,400,401,403,409,429) or res.headers.get_content_type()!='application/json':raise ValueError('服务器响应异常')
        result=json.loads(res.read(16000000))
        reply=dict(status=res.status,session=result.pop('_session',None),data=result)
        if res.status==429:
            reply['retryAfter']=res.getheader('Retry-After','') or ''
        return reply
    finally:h.close()

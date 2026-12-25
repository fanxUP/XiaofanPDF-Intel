from languages import ui_text
"""OpenAI chat-completions transport. No redirects, tools, remote file or HTML loading."""
import json,base64,os
from pathlib import Path
from urllib.parse import urlsplit
from PySide6.QtNetwork import QNetworkAccessManager,QNetworkRequest,QNetworkReply,QNetworkProxy
from PySide6.QtCore import QObject,Signal,QUrl,QSaveFile,QIODevice
import mac_support as win32crypt

PRESETS={
    'Ollama':('http://127.0.0.1:11434/v1','qwen2.5:32b'),
    'LM Studio':('http://127.0.0.1:1234/v1',''),
    'OpenAI':('https://api.openai.com/v1',''),
    'DeepSeek':('https://api.deepseek.com/v1',''),
    '通义千问':('https://dashscope.aliyuncs.com/compatible-mode/v1',''),
    '硅基流动':('https://api.siliconflow.cn/v1',''),
    '自定义':('','')}
CONFIG=Path(os.environ['LOCALAPPDATA'])/'XiaofanPDF-OSS'/'assistant.json'

def endpoint(url):
    url=url.strip().rstrip('/')
    if url.endswith('/chat/completions'):url=url[:-17]
    parts=urlsplit(url)
    if (not parts.hostname or parts.username is not None or parts.query or parts.fragment or
        '\\' in url or any(c.isspace() for c in url) or not QUrl(url).isValid() or
        QUrl(url).host().lower()!=parts.hostname):
        raise ValueError(ui_text('请填写 API 基础地址，不含密钥、参数或账号。'))
    local=parts.hostname in ('127.0.0.1','localhost','::1')
    if parts.scheme!='https' and not (parts.scheme=='http' and local):
        raise ValueError(ui_text('远程服务请使用 HTTPS，本机服务可用 http://127.0.0.1。'))
    return url,local

def load():
    try:
        data=json.loads(CONFIG.read_text('utf8'))
        if data['active'] in PRESETS and isinstance(data['profiles'],dict):return data
    except Exception:pass
    return {'active':'Ollama','profiles':{}}

def profile(data,name=None):
    name=name or data['active'];item=data['profiles'].get(name,{})
    url,model=PRESETS[name];url=item.get('url',url);model=item.get('model',model)
    key=''
    if item.get('secret'):
        try:
            raw=win32crypt.CryptUnprotectData(base64.b64decode(item['secret']),url.encode(),None,None,1)[1]
            key=raw.decode()
        except Exception:raise ValueError('请重新输入密钥 / Enter your API key again.')
    return url,model,key

def store(data,name,url,model,key):
    url,_=endpoint(url)
    if not model.strip():raise ValueError(ui_text('请先选择或输入模型名。'))
    secret=base64.b64encode(win32crypt.CryptProtectData(key.encode(),'小范 PDF',url.encode(),None,None,1)).decode() if key else ''
    result={'active':name,'profiles':dict(data['profiles'],**{name:dict(url=url,model=model,secret=secret)})}
    CONFIG.parent.mkdir(parents=True,exist_ok=True)
    f=QSaveFile(str(CONFIG));buf=json.dumps(result,ensure_ascii=False).encode()
    if not f.open(QIODevice.WriteOnly) or f.write(buf)!=len(buf) or not f.commit():raise ValueError(ui_text('无法保存配置。'))
    return result

class Client(QObject):
    token=Signal(str)
    done=Signal(object)
    error=Signal(str)
    def __init__(self,parent):
        super().__init__(parent)
        self.net=QNetworkAccessManager(self);self.reply=None
    def cancel(self):
        reply=self.reply;self.reply=None
        if reply is not None:reply.abort();reply.deleteLater()
    def start(self,config,messages=None,limit=1600,usage=True):
        self.cancel()
        self.config=config;self.messages=messages;self.limit=limit;self.usage=usage
        self.buf=b'';self.result='';self.usage_data={};self.complete=False;self.reason=''
        try:
            base,model,key=config
            url,local=endpoint(base)
            self.net.setProxy(QNetworkProxy(QNetworkProxy.NoProxy if local else QNetworkProxy.DefaultProxy))
            req=QNetworkRequest(QUrl(url+('/models' if messages is None else '/chat/completions')))
            req.setAttribute(QNetworkRequest.RedirectPolicyAttribute,QNetworkRequest.ManualRedirectPolicy)
            req.setTransferTimeout(180000)
            if key:
                if not key.isascii() or not key.isprintable():raise ValueError(ui_text('密钥包含无效字符。'))
                req.setRawHeader(b'Authorization',b'Bearer '+key.encode())
            if messages is None:reply=self.net.get(req)
            else:
                if not model.strip():raise ValueError(ui_text('请先填写模型名称。'))
                req.setRawHeader(b'Content-Type',b'application/json')
                req.setRawHeader(b'Accept',b'text/event-stream, application/json')
                payload=dict(model=model,messages=messages,stream=True)
                payload['max_completion_tokens' if 'api.openai.com/' in url else 'max_tokens']=limit
                if usage:payload['stream_options']={'include_usage':True}
                reply=self.net.post(req,json.dumps(payload,ensure_ascii=False).encode())
            self.reply=reply
            reply.readyRead.connect(lambda:self.read(reply))
            reply.finished.connect(lambda:self.finish(reply))
        except (ValueError,TypeError) as e:self.error.emit(str(e))
    def fail(self,msg):
        self.cancel();self.error.emit(msg)
    def chunk(self,data):
        if data==b'[DONE]':self.complete=True;return
        obj=json.loads(data)
        if obj.get('error'):raise ValueError
        if obj.get('usage'):self.usage_data=obj['usage']
        for choice in obj.get('choices',[])[:1]:
            info=choice.get('delta') or choice.get('message') or {}
            piece=info.get('content')
            if isinstance(piece,str) and piece:
                self.result+=piece;self.token.emit(piece)
            if choice.get('finish_reason'):
                self.reason=choice['finish_reason'];self.complete=True
    def read(self,r):
        if r is not self.reply:return
        self.buf+=bytes(r.readAll())
        if len(self.buf)>8000000 or len(self.result)>120000:return self.fail(ui_text('响应过长，请缩小范围。'))
        if self.messages is None or r.attribute(QNetworkRequest.HttpStatusCodeAttribute)!=200:return
        if self.buf.lstrip().startswith(b'{'):return
        try:
            while b'\n' in self.buf:
                line,self.buf=self.buf.split(b'\n',1)
                if line.startswith(b'data:') and line[5:].strip():self.chunk(line[5:].strip())
        except Exception:self.fail(ui_text('无法解析流式响应，请检查模型和接口协议。'))
    def finish(self,r):
        if r is not self.reply:return
        self.read(r)
        if r is not self.reply:return
        code=r.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        self.reply=None;r.deleteLater()
        if code!=200 or r.error()!=QNetworkReply.NoError:
            if code in (400,422) and self.usage and b'stream_options' in self.buf:
                return self.start(self.config,self.messages,self.limit,False)
            msg={401:ui_text('密钥无效'),403:ui_text('没有访问权限'),404:ui_text('地址或模型不存在'),429:ui_text('请求过多或额度不足'),
                 400:ui_text('请求参数或上下文长度不受支持'),413:ui_text('文档过长'),503:ui_text('模型暂不可用')}.get(code,ui_text('请检查服务地址、网络和模型状态'))
            if code==403:
                from ai_diagnostics import forbidden
                headers=[bytes(r.rawHeader(name)).decode('ascii','ignore') for name in ('x-request-id','x-dashscope-request-id','x-acs-request-id')]
                msg=forbidden(self.buf,headers,self.config[2],self.messages is None)
            return self.error.emit(ui_text('连接失败（{0}） · {1}').format(code or '网络',msg))
        try:
            if self.messages is None:
                names=[m['id'] for m in json.loads(self.buf)['data'] if isinstance(m.get('id'),str)]
                self.done.emit(names);return
            if self.buf.strip().startswith(b'{'):self.chunk(self.buf);self.complete=True
            elif self.buf.startswith(b'data:'):self.chunk(self.buf[5:].strip())
            if not self.result.strip() or not self.complete or self.reason not in ('','stop','length'):raise ValueError
            used=self.usage_data.get('total_tokens') or 0
            self.done.emit((self.result.strip(),int(used),self.reason=='length'))
        except Exception:self.error.emit(ui_text('未收到完整回答，请检查接口是否支持聊天补全。'))


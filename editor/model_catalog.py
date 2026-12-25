"""On-demand discovery. A catalog entry alone never proves chat access."""
import json,re
from PySide6.QtWidgets import QComboBox,QMessageBox,QStyle
from PySide6.QtCore import Qt,QUrl
from PySide6.QtNetwork import QNetworkAccessManager,QNetworkRequest,QNetworkProxy
from languages import ui_text as tr
from ai_api import endpoint
from PySide6.QtGui import QColor

def bailian(base):
    host=QUrl(base).host().lower()
    return base.endswith('/compatible-mode/v1') and (host.endswith('.maas.aliyuncs.com') or
        host in ('dashscope.aliyuncs.com','dashscope-intl.aliyuncs.com','dashscope-us.aliyuncs.com'))

def rank(name):
    s=name.lower()
    return (not s.startswith('qwen'),bool(re.search(r'\d{4}-\d\d|preview|snapshot|-\d{4}$',s)),
            not bool(re.match(r'^qwen[\d.]*-(max|plus|flash|turbo)$',s)),s!='qwen4-max',s)

class Models(QComboBox):
    def showPopup(self):
        if not self.loaded and self.reply is None and self.ui.testbtn.isEnabled():
            self.fetch(True)
        elif self.count():
            super().showPopup()

    def bind(self,ui):
        self.ui=ui
        self.net=QNetworkAccessManager(self)
        self.reply=None
        self.completer().setFilterMode(Qt.MatchContains)
        self.completer().setCaseSensitivity(Qt.CaseInsensitive)
        ui.key.textChanged.connect(self.reset_list)
        ui.url.textChanged.connect(self.reset_list)
        ui.finished.connect(self.stop)
        ui.only.toggled.connect(self.populate)
        self.reset_list()

    def reset_list(self):
        self.ui.client.cancel()
        self.loaded=False
        self.names=set()
        self.vision=set()
        self.good=set()
        self.tried=set()
        self.ui.only.setChecked(False)
        self.stop()
        self.ui.msg.clear()

    def stop(self,*args):
        old,self.reply=self.reply,None
        if old is not None:
            old.abort()
            old.deleteLater()
        self.populate()
        self.busy(False)

    def busy(self,on):
        u=self.ui
        for field in (u.listbtn,u.testbtn,u.only,self):
            field.setEnabled(not on)
        u.scan.setEnabled(bool(self.names) or on)
        u.scan.setText(tr('停止') if on else tr('批量验证'))

    def populate(self,*args):
        current=self.currentText().strip()
        names=self.good if self.ui.only.isChecked() else self.names|self.good
        self.clear()
        for name in sorted(names,key=lambda n:(n not in self.good,rank(n))):
            self.addItem(name)
            if name in self.vision:
                self.setItemData(self.count()-1,QColor('#5744c9'),Qt.ForegroundRole)
                self.setItemData(self.count()-1,tr('支持图片输入'),Qt.ToolTipRole)
            if name in self.good:
                self.setItemData(self.count()-1,self.style().standardIcon(
                    QStyle.StandardPixmap.SP_DialogApplyButton),Qt.DecorationRole)
        self.setCurrentIndex(self.findText(current))
        self.setEditText(current)

    def fetch(self,popup=False):
        self.popup=popup
        self.ui.only.setChecked(False)
        self.pending=set()
        self.visual_ids=set()
        self.page=1
        self.seen=0
        self.busy(True)
        self.ui.msg.setText(tr('正在连接，请稍候…'))
        self.native=bailian(self.ui.config()[0].rstrip('/').removesuffix('/chat/completions'))
        self.send()

    def send(self,name=None):
        raw,_,key=self.ui.config()
        try:
            base,local=endpoint(raw)
            if key and not (key.isascii() and key.isprintable()):
                raise ValueError(tr('密钥包含无效字符。'))
        except ValueError as e:
            self.stop()
            self.ui.msg.setText(str(e))
            return
        self.net.setProxy(QNetworkProxy(QNetworkProxy.NoProxy if local else QNetworkProxy.DefaultProxy))
        path=base+('/chat/completions' if name else '/models')
        if not name and self.native:
            path=base.removesuffix('/compatible-mode/v1')+f'/api/v1/models?capabilities=TG&capabilities=VU&page_no={self.page}&page_size=100'
        req=QNetworkRequest(QUrl(path))
        req.setAttribute(QNetworkRequest.RedirectPolicyAttribute,QNetworkRequest.ManualRedirectPolicy)
        req.setTransferTimeout(25000)
        if key:req.setRawHeader(b'Authorization',b'Bearer '+key.encode())
        if name:
            req.setRawHeader(b'Content-Type',b'application/json')
            body=dict(model=name,messages=[dict(role='user',content='Reply OK')],stream=False)
            body['max_completion_tokens' if QUrl(base).host()=='api.openai.com' else 'max_tokens']=2
            r=self.net.post(req,json.dumps(body).encode())
        else:
            r=self.net.get(req)
        self.reply=r
        r.finished.connect(lambda:self.receive(r,name))

    def receive(self,r,name):
        if r is not self.reply:return
        self.reply=None
        code=r.attribute(QNetworkRequest.HttpStatusCodeAttribute) or 0
        raw=bytes(r.readAll())
        r.deleteLater()
        try:
            data=json.loads(raw)
            if not isinstance(data,dict):data={}
        except (ValueError,RecursionError):data={}
        ok=200<=code<300 and not data.get('error')
        if name:
            choices=data.get('choices')
            if ok and isinstance(choices,list) and choices and isinstance(choices[0],dict) and isinstance(choices[0].get('message'),dict):
                self.good.add(name)
            elif code not in (400,403,404,422):
                self.finish_scan(f'HTTP {code}')
                return
            self.tried.add(name)
            self.next_test()
            return
        out=data.get('output') if self.native else data
        rows=out.get('models' if self.native else 'data') if isinstance(out,dict) else None
        if not ok or not isinstance(rows,list):
            if self.native and self.page==1 and code in (200,400,403,404,405):
                self.native=False
                self.send()
                return
            self.stop()
            self.ui.msg.setText(tr('获取模型列表')+f' · HTTP {code} · '+tr('手动输入或从列表选择'))
            return
        if self.page==1:self.previous=None
        repeated=rows==self.previous
        self.previous=rows
        for item in rows:
            model=item.get('model' if self.native else 'id') if isinstance(item,dict) else item
            if (isinstance(model,str) and 0<len(model)<=256 and model.isprintable()
                and model.strip() and not re.search(r'embed|rerank|whisper|dall-e|tts|moderation|text-to-image',model,re.I)):
                self.pending.add(model.strip())
                if isinstance(item,dict) and isinstance(item.get('capabilities'),list) and 'VU' in item['capabilities']:
                    self.visual_ids.add(model.strip())
        self.seen+=len(rows)
        total=out.get('total')
        if self.native and isinstance(total,int) and self.seen<total:
            if self.page>=100 or not rows or repeated:
                self.stop()
                self.ui.msg.setText(tr('获取模型列表')+' · '+tr('未完成'))
                return
            self.page+=1
            self.send()
            return
        self.names=self.pending
        self.vision=self.visual_ids
        self.loaded=bool(self.names)
        self.stop()
        self.ui.msg.setText(tr('候选 {0} 个，权限以验证结果为准。').format(len(self.names))+('  '+tr('紫色模型支持图片输入。') if self.vision else ''))
        if self.popup and self.count() and self.ui.isActiveWindow():
            super().showPopup()

    def verify(self):
        if self.reply is not None:
            self.stop()
            self.ui.msg.setText(self.summary()+' · '+tr('未完成'))
            return
        pool=self.names-self.good
        fresh=pool-self.tried
        if not pool:
            self.finish_scan()
            return
        queue=sorted(fresh or pool,key=rank)[:20]
        config=self.ui.config()
        if QMessageBox.question(self.ui,tr('批量验证'),tr('将依次发送 {0} 条短测试，可能计费，不含文档。继续？').format(len(queue)),
             QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes or config!=self.ui.config():return
        if not fresh:self.tried.clear()
        self.queue=queue
        self.total=len(queue)
        self.busy(True)
        self.next_test()

    def next_test(self):
        if not self.queue:
            self.finish_scan()
            return
        name=self.queue.pop(0)
        self.ui.msg.setText(f'{self.total-len(self.queue)}/{self.total}  ·  '+self.summary())
        self.send(name)

    def summary(self):
        return tr('已验证 {0} 个，待测 {1} 个。').format(len(self.good),len(self.names-self.tried-self.good))

    def finish_scan(self,error=''):
        self.stop()
        self.ui.only.setChecked(bool(self.good))
        if self.good and not self.currentText().strip():self.setCurrentIndex(0)
        self.ui.msg.setText(self.summary()+(' · '+error if error else ''))

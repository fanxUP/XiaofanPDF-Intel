import languages as lang
from languages import ui_text
"""Local-first reading assistant. Model outputs remain plain text until explicitly applied."""
from design import *
import html,re
import ai_api as api
import ai_docs as docs
import ai_vision
import ai_layout
import ai_memory
import ai_archive
import ai_library
from model_catalog import Models
from PySide6.QtWidgets import QCheckBox

class Settings(QDialog):
    def __init__(self,parent,data):
        super().__init__(parent);self.setWindowTitle(ui_text('AI 设置'));self.setMinimumWidth(480)
        self.data=data;self.client=api.Client(self)
        self.client.error.connect(self.error);self.client.done.connect(self.test_finished)
        main=box(self,True,22,10)
        main.addWidget(label(ui_text('连接模型'),19,'#23284c',True))
        main.addWidget(label(ui_text('支持 OpenAI 兼容的 Chat Completions 接口'),12,'#727892'))
        self.name=QComboBox();display={'通义千问':'Qwen','硅基流动':'SiliconFlow','自定义':ui_text('自定义')} if lang.code!='zh' else {}
        for provider in api.PRESETS:self.name.addItem(display.get(provider,provider),provider)
        self.name.setCurrentIndex(self.name.findData(data['active']))
        self.url=QLineEdit();self.key=QLineEdit();self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText(ui_text('本机服务通常可以留空'))
        self.model=Models();self.model.setEditable(True);self.model.setInsertPolicy(QComboBox.NoInsert)
        self.model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.model.lineEdit().setPlaceholderText(ui_text('手动输入或从列表选择'))
        for caption,field in [(ui_text('服务商'),self.name),(ui_text('API 基础地址'),self.url),('API Key',self.key),(ui_text('对话模型'),self.model)]:
            row=box();title=label(caption,13);title.setFixedWidth(124);title.setWordWrap(True);row.addWidget(title);row.addWidget(field,1);main.addLayout(row)
        self.msg=label('',12,'#5a6581');self.msg.setWordWrap(True);self.msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.listbtn=button('',ui_text('获取模型列表'),lambda:self.request(False),'accent')
        self.testbtn=button('',ui_text('测试连接'),lambda:self.request(True),'outline')
        self.only=QCheckBox(ui_text('仅看已验证'))
        self.scan=button('',ui_text('批量验证'),self.model.verify,'accent')
        row=box();row.addWidget(self.only);row.addStretch();row.addWidget(self.listbtn);row.addWidget(self.scan);row.addWidget(self.testbtn);main.addLayout(row)
        self.model.bind(self)
        main.addWidget(self.msg)
        note=label(('密钥在本机加密保存，切换地址会清空输入框。' if __import__('languages').code.startswith('zh') else 'Keys are encrypted locally. Changing the address clears this field.'),12,'#68728a')
        note.setWordWrap(True);main.addWidget(note)
        row=box();row.addStretch();row.addWidget(button('',ui_text('取消'),self.reject))
        self.savebtn=button('',ui_text('保存并返回'),self.save,'primary')
        row.addWidget(self.savebtn);main.addLayout(row)
        for btn in self.findChildren(QPushButton):btn.setAutoDefault(False)
        self.savebtn.setDefault(True)
        self.name.currentTextChanged.connect(self.refresh);self.url.textEdited.connect(self.changed)
        self.refresh();self.finished.connect(lambda _:self.client.cancel())
    def changed(self):
        self.key.clear();self.client.cancel();self.model.clear();self.error(ui_text('已更换地址，请重新填写模型和密钥。'))
    def refresh(self):
        self.model.reset_list();name=self.name.currentData()
        self.error(ui_text('右侧可继续提问。新配置在保存后生效。'))
        try:url,model,key=api.profile(self.data,name)
        except ValueError as e:url,model=api.PRESETS[name];key='';self.error(str(e))
        self.url.setPlaceholderText('openAiCompatible  ·  https://…/compatible-mode/v1' if name=='自定义' else '')
        if name=='自定义' and not url and lang.code=='zh':
            self.error('工作空间接口请先粘贴 openAiCompatible 完整地址，再填 apiKey，点击模型下拉箭头。')
        self.url.setText(url);self.model.clear();self.model.setEditText(model);self.key.setText(key)
    def config(self):return self.url.text().strip(),self.model.currentText().strip(),self.key.text().strip()
    def error(self,msg):
        self.model.busy(False);self.msg.setText(msg)
    def request(self,test):
        if not test:
            self.model.fetch()
            return
        self.testing=self.config()
        self.model.busy(True)
        self.scan.setEnabled(False)
        self.msg.setText(ui_text('正在连接，请稍候…'))
        self.client.start(self.testing,[dict(role='user',content=ui_text('只回复 OK'))],128)
    def test_finished(self,result):
        if getattr(self,'tour',None) and self.config()==self.testing:self.tour.progress.event_done('tested')
        self.model.good.add(self.testing[1])
        self.model.populate()
        self.error(ui_text('连接成功，模型已响应。点“保存并返回”即可使用。'))
    def save(self):
        try:self.data=api.store(self.data,self.name.currentData(),*self.config())
        except Exception as e:self.error(str(e));return
        self.accept()

class Prompt(QPlainTextEdit):
    send=Signal()
    def keyPressEvent(self,e):
        if e.key() in (Qt.Key_Return,Qt.Key_Enter) and not e.modifiers():
            self.send.emit();return
        super().keyPressEvent(e)

class Assistant(QFrame):
    def __init__(self,w):
        super().__init__();self.w=w;self.settings=api.load();self.setFixedWidth(350 if lang.code=="zh" else 405);self.setObjectName('aiSide')
        self.setStyleSheet('''QFrame#aiSide{background:white;border-left:1px solid #dfe2ee}
            QPlainTextEdit{border:1px solid #d9daed;border-radius:10px;padding:7px;background:#fafaff}
            QPlainTextEdit:focus{border:1px solid #7366ea}
            QTextBrowser{border:none;background:white;padding:0px;font-size:14px}
            QPushButton#outline{padding:7px 9px}''')
        main=box(self,True,(15,12,15,14),9)
        row=box();row.addWidget(label(ui_text('小范 AI 助手'),17,'#342d78',True));row.addStretch()
        self.library_path=None;self.document=None;self.restored=''
        self.delete_btn=button('',ui_text('清空')+' ▾',self.manage)
        self.library_btn=button('history','',lambda:ai_library.show(self.w),tip=ui_text('AI 记录与缓存'))
        row.addWidget(self.library_btn)
        row.addWidget(self.delete_btn);row.addWidget(button('',ui_text('设置'),self.configure,'accent'))
        row.addWidget(button('','×',self.toggle,tip=ui_text('收起助手')));main.addLayout(row)
        self.badge=button('',ui_text('模型'),self.configure,'outline');main.addWidget(self.badge)
        self.chat=QTextBrowser();self.chat.setOpenLinks(False);self.chat.setOpenExternalLinks(False)
        self.chat.anchorClicked.connect(self.jump);main.addWidget(self.chat,1)
        self.actions=QWidget();r=box(self.actions,False,0,4)
        self.apply=button('',ui_text('替换选区'),self.replace,'primary');r.addWidget(self.apply)
        r.addWidget(button('',ui_text('复制'),self.copy,'outline'));r.addWidget(button('',ui_text('重新生成'),self.retry,'accent'));r.addStretch()
        main.addWidget(self.actions)
        self.state=label('',12,'#656f88');self.state.setWordWrap(True);main.addWidget(self.state)
        row=box(None,False,0,4)
        for title in [ui_text('总结'),ui_text('润色'),ui_text('翻译'),ui_text('纠错')]:
            row.addWidget(button('',title,lambda s=title:self.send(s),'outline'))
        main.addLayout(row)
        self.whole=button('text',ui_text('整份 PDF')+(' · 翻译 / 纠错 / 润色' if lang.code=='zh' else '  ▾'),self.whole_menu,'accent')
        main.addWidget(self.whole)
        self.vision=ai_vision.Vision(self);main.addWidget(self.vision)
        self.input=Prompt();self.input.setPlaceholderText(ui_text('提问或输入修改要求…\nEnter 发送，Shift + Enter 换行'))
        self.input.setFixedHeight(79);self.input.send.connect(self.send);main.addWidget(self.input)
        row=box();self.scope=QComboBox();self.scope.addItems([ui_text('全文问答'),ui_text('当前页'),ui_text('所选文字')])
        row.addWidget(self.scope);row.addStretch()
        self.auto_pic=QCheckBox(ui_text('自动识图'))
        self.auto_pic.setChecked(True)
        self.auto_pic.setStyleSheet('font-size:12px')
        self.auto_pic.setToolTip(ui_text('自动选取相关图表和扫描页。纯文字模型请取消勾选。'))
        row.addWidget(self.auto_pic)
        self.submit=button('',ui_text('发送'),lambda:self.stop() if self.busy else self.send(),'primary');row.addWidget(self.submit);main.addLayout(row)
        row=box()
        self.usage=label('',11,'#737a95');self.usage.setWordWrap(True);row.addWidget(self.usage,1)
        self.memory_btn=button('',ui_text('识图与缓存'),lambda:ai_memory.configure(self),'accent')
        row.addWidget(self.memory_btn);main.addLayout(row)
        self.preview='';self.dialog=None
        self.client=api.Client(self);self.client.token.connect(self.stream);self.client.done.connect(self.received);self.client.error.connect(self.error)
        self.extract=docs.Extract(self);self.extract.ready.connect(self.prepared);self.extract.progress.connect(self.state.setText)
        self.paint_timer=QTimer(self);self.paint_timer.setSingleShot(True);self.paint_timer.timeout.connect(self.paint_chat)
        self.total=0;self.estimated=0;self.set_profile();self.clear();self.hide()
    def set_profile(self):
        try:
            self.config=api.profile(self.settings)
            url,local=api.endpoint(self.config[0])
            name=(ui_text('本机') if local else ui_text('远程'))+'  ·  '+(self.settings['active'] if lang.code=='zh' else {'通义千问':'Qwen','硅基流动':'SiliconFlow','自定义':ui_text('自定义')}.get(self.settings['active'],self.settings['active']))+'  /  '+self.config[1]
            self.badge.setText(QFontMetrics(self.badge.font()).elidedText(name,Qt.ElideMiddle,282))
            self.badge.setToolTip(url+ui_text('   ·   点击切换'))
        except Exception:self.config=None;self.badge.setText(ui_text('请配置模型'))
    def toggle(self):
        if self.isHidden():
            self.show()
            if self.w.inline and self.w.inline.textCursor().hasSelection():self.scope.setCurrentIndex(2)
            if not self.w.inline:self.input.setFocus(Qt.OtherFocusReason)
        else:
            self.vision.cancel()
            if self.dialog:self.dialog.reject()
            if self.busy:self.stop()
            self.hide()
        if not self.w.inline:self.w.fit_timer.start(50)
        elif getattr(self.w.inline.par,'scan',False):
            self.w.inspect_scan.setVisible(self.isHidden())
            self.w.inspect_scan.place()
    def configure(self):
        if self.dialog is None:
            dialog=self.dialog=Settings(self,self.settings)
            dialog.setWindowModality(Qt.NonModal)
            dialog.finished.connect(self.settings_closed)
            dialog.adjustSize()
            # Keep the question field uncovered even in a narrow window.
            box=self.w.frameGeometry()
            dialog.move(box.left()+max(0,(self.x()-dialog.width())//2),
                        box.top()+max(0,(box.height()-dialog.height())//2))
        self.dialog.showNormal();self.dialog.raise_();self.dialog.activateWindow()
    def settings_closed(self,code):
        dialog=self.dialog;self.dialog=None
        if code==QDialog.Accepted:
            previous=self.config;self.settings=dialog.data;self.set_profile()
            if previous!=self.config:
                draft=self.input.toPlainText();scope=self.scope.currentIndex()
                shots=self.vision.items
                self.reset_view();self.vision.set_items(shots);self.input.setPlainText(draft);self.scope.setCurrentIndex(scope)
                self.input.moveCursor(QTextCursor.End)
            if not self.busy:self.state.setText(ui_text('设置已保存，可以输入问题。'))
        dialog.deleteLater()
        QTimer.singleShot(0,self,self.focus_prompt)
    def focus_prompt(self):
        if self.isVisible() and not self.dialog and not QApplication.activeModalWidget():
            if QApplication.activeWindow() is None:self.w.activateWindow()
            self.input.setFocus(Qt.OtherFocusReason)
    def activity(self,active):
        self.busy=active;self.submit.setText(ui_text('停止') if active else ui_text('发送'))
        self.library_btn.setEnabled(not active)
        self.delete_btn.setEnabled(not active)
        self.memory_btn.setEnabled(not active)
        if not active:
            if self.extract.store.db is not None:ai_library.remember(self.document,self.library_path,True)
            self.extract.store.close()
        self.auto_pic.setEnabled(not active)
        self.vision.setEnabled(not active)
        self.scope.setEnabled(not active)
    def stop(self):
        if getattr(self,'visual',False) and self.busy:self.input.setPlainText(self.last_input)
        if self.extract.store.db is not None:ai_library.remember(self.document,self.library_path,True)
        self.turns=[];self.extract.stop();self.client.cancel();self.client.messages=None;self.current=[];self.activity(False);self.state.setText(ui_text('已停止，未修改原文。'))
        self.actions.hide()
    def bind_document(self,doc):
        self.clear()
        self.document=doc
        if doc and ai_memory.options().get('chat',True):
            try:self.history,failed=ai_archive.load(doc)
            except Exception:failed=True
            if failed:self.restored=ui_text('部分对话无法读取')
            elif self.history:self.restored=ui_text('已恢复 {0} 轮对话').format(len(self.history))
            self.paint_chat()

    def reset_view(self):
        previous=self.history
        notice=self.restored
        self.clear()
        self.history=previous
        self.state.setText(notice)
        self.paint_chat()

    def manage(self):
        menu=QMenu(self)
        choices=[ui_text('清空本文档对话'),ui_text('清空本文档缓存'),ui_text('清空本文档对话和缓存')]
        actions=[menu.addAction(text) for text in choices]
        selected=menu.exec(self.delete_btn.mapToGlobal(QPoint(0,self.delete_btn.height())))
        menu.deleteLater()
        if selected not in actions:return
        index=actions.index(selected)
        doc=self.document
        if QMessageBox.question(self,choices[index],self.w.filename+'\n'+choices[index]+'？',
             QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes or doc!=self.document:return
        self.erase(index!=1,index!=0)

    def erase(self,chat,cache):
        if self.busy:return
        try:
            if cache:
                ai_memory.remove_document(self.document,self.w.pages,self.settings['profiles'])
                self.extract.data=[];self.extract.notes={};self.extract.regions={}
            if chat:
                ai_archive.remove(self.document)
                self.clear()
            ai_library.remember(self.document,self.library_path)
            self.state.setText(ui_text('已清空所选内容'))
        except Exception:self.state.setText(ui_text('清空失败，请重试'))

    def clear(self):
        self.restored='';self.visible_turns=30
        self.vision.cancel();self.vision.set_items([]);self.vision.last=[];self.visual=False
        self.note_batches=[];self.note_pages=[];self.reused=0;self.page_hits=0
        self.auto_count=0;self.detected=0
        self.turns=[];self.current=[];self.client.messages=None
        self.stop();self.preview='';self.history=[];self.result='';self.question='';self.pages_ref=None;self.target=None
        self.refs=set();self.state.setText('');self.input.clear();self.scope.setCurrentIndex(0)
        self.tokens();self.paint_chat()
    def tokens(self):
        text=ui_text('本次启动  ·  {0:,} Token').format(self.total)
        if self.estimated:text+=ui_text('  +  约 {0:,}（估算）').format(self.estimated)
        self.usage.setText(text)
    def error(self,msg):
        if self.visual and self.busy:
            self.current=[];self.turns=[];self.client.messages=None
            self.input.setPlainText(self.last_input)
            msg+=' '+ui_text('自动选取相关图表和扫描页。纯文字模型请取消勾选。' if self.auto_count else '请确认模型支持图片输入，或缩小选区后重试。')
        self.w.guide_event('aierror')
        self.activity(False);self.actions.hide();self.state.setText(msg);self.paint_chat()
    def retry(self):
        self.vision.set_items(self.vision.last)
        self.input.setPlainText(self.last_input);self.scope.setCurrentIndex(self.last_scope);self.send(self.last_kind)
    def whole_menu(self):
        menu=QMenu(self)
        for name in ('翻译','纠错','润色'):
            menu.addAction(ui_text(name),lambda checked=False,n=name:self.send(ui_text(n),whole=True))
        menu.exec(self.whole.mapToGlobal(self.whole.rect().bottomLeft()))
    def send(self,kind='',whole=False):
        if self.busy:
            self.state.setText(ui_text('正在处理上一条请求，可点“停止”后再发送。'));return
        if not self.w.pages:return
        if not self.config or not self.config[1]:self.configure();return
        user=self.input.toPlainText().strip()
        if not kind and not user and self.vision.items:kind=ui_text('总结')
        if not kind and not user:self.input.setFocus();self.state.setText(ui_text('请输入问题或点击上方快捷操作。'));self.w.guide_event('aihint',self.state.text());return
        if len(user)>2400:return self.error(ui_text('问题请控制在 2400 字以内。'))
        scope=self.scope.currentIndex()
        edit=kind in (ui_text('润色'),ui_text('翻译'),ui_text('纠错')) or (not kind and self.scope.currentIndex()==2)
        tasks={ui_text('润色'):'润色文字，保持原意和语气',ui_text('翻译'):('中文译为英文，外文译为简体中文' if lang.code=='zh' else 'Translate into '+lang.LANGS[lang.code]+'. If already in this language, translate into '+('Chinese' if lang.code=='en' else 'English')),ui_text('纠错'):'仅纠正错别字、语法和标点，原文正确时原样返回',ui_text('总结'):'总结整份文档的主题、要点和行动事项，标注依据页码'}
        if kind and edit and (whole or (not self.vision.items and not (self.w.inline and self.w.inline.textCursor().hasSelection()))):
            if not self.w.finish():return
            from ai_document_edit import DocumentEdit
            dialog=DocumentEdit(self,kind,tasks[kind])
            try:dialog.exec()
            finally:dialog.deleteLater()
            return
        self.note_batches=[];self.note_pages=[];self.reused=0;self.page_hits=0
        self.vision.cancel()
        if self.vision.items:
            return self.ask_images(kind,user,tasks)
        self.auto_count=self.detected=0
        self.visual=False
        self.vision.last=[]
        target=None;ed=self.w.inline
        if edit:
            if not ed or not ed.textCursor().hasSelection():
                self.state.setText(ui_text('请先点击 PDF 正文，拖选要处理的文字。'));self.w.guide_event('aihint',self.state.text());return
            c=ed.textCursor();selection=c.selectedText().replace('\u2029','\n')
            if len(selection)>7600:return self.error(ui_text('选区超过 7600 字，请分段处理。'))
            target=(ed,ed.document().revision(),c.selectionStart(),c.selectionEnd(),selection)
        elif not self.w.finish():return
        self.last_kind=kind;self.last_scope=scope;self.last_input=user
        self.preview=selection if edit else ''
        self.request_text=(tasks.get(kind,'')+' '+user).strip()
        self.question=self.request_text if lang.code=='zh' else (kind+' '+user).strip()
        self.target=target;self.summary=kind==ui_text('总结');self.pages_ref=self.w.pages
        self.result='';self.refs=set();self.missing=[];self.actions.hide();self.activity(True);self.paint_chat()
        self.turns=[];self.partial=[];self.reducing=False;self.is_edit=edit;self.input.clear()
        if edit:return self.prepared([(self.w.idx+1,selection)],[])
        items=list(enumerate(self.w.pages,1)) if self.summary or self.last_scope==0 else [(self.w.idx+1,self.w.page())]
        options=ai_memory.options()
        self.limit=options['summary' if self.summary else 'qa']
        auto=self.auto_pic.isChecked() and self.limit>0 and (self.summary or self.last_scope==0)
        self.extract.start(items,auto,options['enabled'],self.config[:2],self.document)
    def ask_images(self,kind,user,tasks):
        shots=self.vision.items
        tasks[ui_text('总结')]=ui_text('概括图片内容，提取表格和关键数据。')
        self.request_text=(tasks.get(kind,'')+' '+user).strip()
        config=self.config
        url,local=api.endpoint(config[0])
        if not local or 'cloud' in config[1].lower():
            if not ai_vision.confirm(self,url,shots) or self.config!=config or self.vision.items!=shots:return
        self.last_kind=kind;self.last_scope=self.scope.currentIndex();self.last_input=user
        self.detected=0;self.auto_count=0;self.visual=True;self.vision.last=shots
        self.refs={s.page for s in shots}
        self.question=' / '.join(f'#{i+1} · P{s.page}' for i,s in enumerate(shots))+' · '+(kind+' '+user).strip()
        self.target=None;self.is_edit=False;self.summary=False;self.missing=[]
        self.preview='';self.result='';self.partial=[];self.maximum=1
        self.turns=[ai_vision.messages(shots,self.request_text)]
        self.actions.hide();self.activity(True);self.input.clear();self.paint_chat()
        self.run()
    def prepared(self,data,missed):
        if not self.busy:return
        shots={};reused={}
        query=self.last_input
        if (not self.is_edit and not self.summary and self.last_scope==0 and self.history
                and not re.search(r'第\s*\d+\s*页|page\s*\d+',query,re.I)
                and re.search(r'继续|接着|上一|刚才|上次|上述|这个|那个|它|这些|再说|why|that|continue|previous',query,re.I)):
            q,s,refs=self.history[-1]
            if refs:
                cited=[i for i in re.findall(r'第\s*(\d+)\s*页',s) if int(i) in refs]
                query+=' '+q[:250]+' '+' '.join('第'+i+'页' for i in cited[:2])
        if not self.is_edit:
            self.page_hits=self.extract.hits
            if (self.document and not self.w.dirty and self.w.pages is self.pages_ref
                    and self.extract.store.db is not None and len(self.extract.keys)==len(self.pages_ref)):
                self.extract.store.put(ai_memory.digest('folder-pages',self.document),
                                       [self.extract.keys[i] for i in range(1,len(self.pages_ref)+1)])
        if not self.is_edit and getattr(self.extract,'regions',None):
            regions=self.extract.regions
            self.detected=len(regions)
            if self.w.pages is not self.pages_ref:
                self.stop();return
            seen=set()
            notes=self.extract.notes
            ranked_text=dict(data)
            for i,s in notes.items():ranked_text[i]=ranked_text.get(i,'')+' '+s
            for i in ai_layout.select(regions,ranked_text.items(),query,self.summary,self.limit):
                if i in notes:
                    reused[i]=notes[i]
                    continue
                r=regions[i]
                rect=None if r.rect==(0,0,1,1) else r.rect
                limit=1500 if r.kind in ('grid','scan') else 1152
                try:shot=ai_vision.capture(self.pages_ref[i-1],i-1,rect,limit)
                except Exception:continue
                if self.summary and shot.jpeg in seen and i not in missed:continue
                shots[i]=shot
                seen.add(shot.jpeg)
            self.reused=len(reused)
            self.auto_count=len(shots)+self.reused
            self.visual=bool(shots)
            if shots or reused:
                # Retrieve against OCR first, then omit the duplicated scan transcript.
                if not self.summary:data=docs.retrieve(data,query,4800)
                data=[(i,s) for i,s in data if not (i in shots and i in self.extract.ocr_pages and not shots[i].crop)]
                data.extend((i,'[本机图片摘要，可能不完整] '+s) for i,s in reused.items())
                present={i for i,_ in data}
                data=sorted(data+[(i,'[图]') for i in shots if i not in present],key=lambda pair:pair[0])
        if not data:
            self.input.setPlainText(self.last_input)
            return self.error(ui_text('没有提取到可用文字，请检查文档或先做 OCR。'))
        self.missing=[i for i in missed if i not in shots and i not in reused]
        if self.is_edit:groups=[data]
        elif self.summary:groups=list(docs.pack(docs.chunks(data)))
        else:groups=[data if shots or reused else docs.retrieve(data,query)]
        self.refs={i for group in groups for i,_ in group}
        history=[]
        if not self.is_edit and not self.summary:
            history=ai_archive.context(self.history if self.last_scope==0 else
                                       [turn for turn in self.history if turn[2]==self.refs])
        self.turns=[]
        batches=list(ai_layout.batches(groups,shots,self.summary))
        for batch,pics in batches:
            body=batch[0][1] if self.is_edit else docs.tagged(batch)
            task='整理这部分的摘要和页码，控制在 250 字内。'+self.request_text if len(batches)>1 else self.request_text
            turn=ai_vision.combine(docs.messages(task,body,history,self.is_edit),pics)
            if history:turn[0]['content']+=' 历史对话只用于理解追问。以当前文档为准，材料不完整时说明限制。'
            pages=[p.page for p in pics if self.extract.store.db is not None and self.extract.note_key(p.page)]
            if pages:ai_memory.request_notes(turn,pages)
            self.note_batches.append(pages)
            self.turns.append(turn)
        self.maximum=len(batches)
        url,local=api.endpoint(self.config[0])
        if (not local or 'cloud' in self.config[1].lower()) and not self.confirm(url,shots):
            self.stop();self.input.setPlainText(self.last_input);return
        if self.busy:self.run()
    def confirm(self,url,shots):
        d=QDialog(self);d.setProperty('helpTopic',13);d.setWindowTitle(ui_text('确认发送至远程 AI'));d.resize(610,490)
        main=box(d,True,18,10)
        dest=label(ui_text('目标  ')+url+ui_text('\n模型  ')+self.config[1],13,'#9c5104',True);dest.setWordWrap(True);main.addWidget(dest)
        tip=ui_text('将发送以下文字，不上传 PDF 文件。请先核对是否含有敏感信息。')
        if shots:tip=ui_text('发送下方文字和图片，请核对敏感信息。')+' '+ui_text('自动识图 {0}/{1} 页').format(len(shots),self.detected)
        if self.reused:tip+=' '+ui_text('复用图片摘要 {0} 页').format(self.reused)
        if self.maximum>1:tip+=ui_text('分 {0} 批发送，随后将中间摘要发往同一服务汇总。').format(self.maximum)
        note=label(tip,13);note.setWordWrap(True);main.addWidget(note)
        view=QPlainTextEdit();view.setReadOnly(True)
        view.setPlainText('\n\n'.join(m['role']+'  ·  '+ai_layout.plain(m['content']) for turns in self.turns for m in turns))
        if shots:
            tabs=QTabWidget()
            tabs.addTab(view,ui_text('文字'))
            for shot in shots.values():
                area=QScrollArea()
                area.setAlignment(Qt.AlignCenter)
                picture=QLabel()
                pix=shot.pix()
                picture.setPixmap(pix.scaled(530,235,Qt.KeepAspectRatio,Qt.SmoothTransformation))
                picture.adjustSize()
                area.setWidget(picture)
                tabs.addTab(area,f'#{tabs.count()+1} · P{shot.page}')
            main.addWidget(tabs,1)
            def zoom():
                area=tabs.currentWidget()
                if area is view:return
                pic=area.widget()
                pix=list(shots.values())[tabs.currentIndex()-1].pix()
                if pic.pixmap().size()==pix.size():pix=pix.scaled(530,235,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                pic.setPixmap(pix);pic.adjustSize()
            z=button('','100% / '+ui_text('适合宽度'),zoom,'outline')
            z.setEnabled(False)
            tabs.currentChanged.connect(lambda i:z.setEnabled(i>0))
            main.addWidget(z)
        else:main.addWidget(view)
        row=box();row.addStretch();row.addWidget(button('',ui_text('取消'),d.reject));ok=button('',ui_text('确认发送'),d.accept,'primary');ok.setAutoDefault(False);row.addWidget(ok);main.addLayout(row)
        accepted=d.exec()==QDialog.Accepted
        d.deleteLater()
        return accepted
    def run(self):
        self.result='';self.current=self.turns.pop(0)
        self.note_pages=self.note_batches.pop(0) if self.note_batches else []
        self.raw_stream=''
        self.intermediate=bool(self.turns or self.partial)
        self.state.setText(ui_text('分段总结  {0} / {1}').format(self.maximum - len(self.turns),self.maximum) if self.intermediate else ui_text('正在生成，首次加载本地模型可能较慢…'))
        limit=700 if self.intermediate else 4096 if self.is_edit else 2400
        self.client.start(self.config,self.current,limit+220*len(self.note_pages))
    def stream(self,s):
        if self.note_pages:
            self.raw_stream+=s
            self.result=self.raw_stream.partition('<PDFNOTE')[0]
        else:self.result+=s
        if not self.paint_timer.isActive():self.paint_timer.start(55)
    def received(self,value):
        s,usage,truncated=value
        if usage:self.total+=usage
        else:
            chars=sum(len(ai_layout.plain(m['content'])) for m in self.current)
            self.estimated+=round((chars+len(s))*.8)+8
            if self.visual:self.usage.setToolTip(ui_text('估算仅含文字'))
        if self.visual:self.current=[];self.client.messages=None
        self.tokens()
        s,notes=ai_memory.parse(s,self.note_pages)
        self.result=s;self.raw_stream=''
        if not s:return self.error(ui_text('未收到完整回答，请检查接口是否支持聊天补全。'))
        if not truncated:
            for i,note in notes.items():
                self.extract.store.put(self.extract.note_key(i),note)
        if truncated:return self.error(ui_text('回答达到长度上限，未提供替换。请缩小范围。'))
        if self.intermediate:
            self.partial.append(s)
            if not self.turns:
                merged='\n'.join(self.partial)
                if self.reducing and len(merged)>=self.previous_size:return self.error(ui_text('摘要过长，请分段总结。'))
                self.reducing=True;self.previous_size=len(merged);self.partial=[]
                blocks=[merged[j:j+7600] for j in range(0,len(merged),7600)]
                self.maximum=len(blocks)
                self.turns=[docs.messages(self.request_text+'。汇总以下分段摘要，保留依据页码，控制在 450 字内。',b) for b in blocks]
            self.run();return
        self.w.guide_event('answer')
        self.activity(False);self.actions.show();self.apply.setVisible(self.is_edit)
        status=ui_text('核对译文或改写结果后再替换。') if self.is_edit else ui_text('参考了 {0} 页材料，请核对原文。').format(len(self.refs))
        if self.detected and self.auto_count>self.reused:status+=' '+ui_text('自动识图 {0}/{1} 页').format(self.auto_count-self.reused,self.detected)
        if self.page_hits:status+='\n'+ui_text('本机读取 {0} 页').format(self.page_hits)
        if self.reused:status+=' · '+ui_text('复用图片摘要 {0} 页').format(self.reused)
        if self.extract.store.failed:status+=' '+ui_text('缓存不可用')
        if self.missing:status+=ui_text(' 未读到文字的页码：')+', '.join(map(str,self.missing[:10]))
        self.state.setText(status);self.paint_chat()
        turn=(self.question,s,self.refs.copy() if not self.is_edit else set())
        self.history.append(turn)
        if self.document and ai_memory.options().get('chat',True):
            try:
                ai_archive.save(self.document,turn)
                ai_library.remember(self.document,self.library_path,True)
            except Exception:self.state.setText(status+' '+ui_text('本轮对话未保存'))
        self.question='';self.result='';self.preview='';self.paint_timer.stop()
        self.paint_chat()
    def paint_chat(self):
        if not self.history and not self.question:
            self.chat.setHtml(ui_text('<div style="color:#343556"><h3>从这份文档开始</h3><p>试试问我「有哪些重要日期？」或点击总结，查看带页码的要点。</p><p>点击正文并选中一段文字，可直接润色、翻译或纠错。</p><p style="color:#747e94">默认使用本机接口。远程发送前可预览内容。回答仅供参考。</p></div>'));return
        def esc(s):return html.escape(s).replace('\n','<br>')
        chunks=[]
        if len(self.history)>self.visible_turns:
            chunks.append('<p><a href="older:1">'+esc(ui_text('查看更早的对话'))+'</a></p>')
        for q,s,refs in self.history[-self.visible_turns:]+([(self.question,self.result,self.refs)] if self.question else []):
            def link(m):
                n=int(m[1])
                return ui_text('<a href="page:{0}" style="color:#5546d5">〔第 {1} 页〕</a>').format(n,n) if n in refs else m[0]
            body=re.sub(r'[\[【〔]?\s*第\s*(\d{1,6})\s*页\s*[\]】〕]?',link,esc(s)) if refs and not (q==self.question and getattr(self,'is_edit',False)) else esc(s)
            if self.preview and q==self.question:
                body=ui_text('<span style="color:#747b91">原文\u3000')+esc(self.preview[:280])+('…' if len(self.preview)>280 else '')+'</span><br><br>'+body
            chunks.append('<p style="color:#5344cb;background-color:#f1efff"><b>'+esc(q)+'</b></p><p style="color:#27334c">'+body+'</p>')
        self.chat.setHtml(''.join(chunks));self.chat.verticalScrollBar().setValue(self.chat.verticalScrollBar().maximum())
    def jump(self,url):
        if url.scheme()=='older' and not self.busy:
            bar=self.chat.verticalScrollBar()
            offset=bar.maximum()-bar.value()
            self.visible_turns+=30;self.paint_chat()
            bar.setValue(max(0,bar.maximum()-offset-200))
            return
        if url.scheme()!='page' or self.busy:return
        i=int(url.path())-1
        if 0<=i<len(self.w.pages):self.w.go(i)
    def copy(self):
        if self.history:QApplication.clipboard().setText(self.history[-1][1])
    def replace(self):
        if not self.target or self.busy or not self.history:return
        ed,rev,a,b,old=self.target
        if ed is not self.w.inline or ed.document().revision()!=rev or self.pages_ref is not self.w.pages:
            return self.error(ui_text('原文已变化，请重新选中文字。'))
        c=ed.textCursor();c.setPosition(a);c.setPosition(b,QTextCursor.KeepAnchor)
        if c.selectedText().replace('\u2029','\n')!=old:return self.error(ui_text('原文已变化，请重新选中文字。'))
        new=self.history[-1][1]
        if old==new:return self.error(ui_text('建议与原文相同，无需替换。'))
        first=QTextCursor(ed.document());first.setPosition(a);first.movePosition(QTextCursor.NextCharacter,QTextCursor.KeepAnchor)
        c.beginEditBlock();c.insertText(new,first.charFormat());c.endEditBlock();ed.setTextCursor(c);ed.validate()
        if ed.error:
            err=ed.error;ed.undo();ed.validate();return self.error(ui_text('无法排版，已恢复原文。')+err)
        self.target=None;self.apply.hide();self.state.setText(ui_text('已替换，Ctrl + Z 撤销。点击收起完成编辑。'));ed.setFocus()


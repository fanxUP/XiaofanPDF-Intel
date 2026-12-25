"""One interactive editor per Windows logon. OCR subprocesses do not enter here."""
import sys,json,os,time
from pathlib import Path
import mac_support
from PySide6.QtCore import QTimer,QIODevice
from PySide6.QtNetwork import QLocalServer,QLocalSocket
from PySide6.QtWidgets import QApplication,QMessageBox

class EditorSession:
    def __init__(self,app):
        self.app=app
        self.name='XiaofanPDF-OSS-mac-'+str(os.getuid())
        import startup_health as health
        if health.SAFE:self.name+='-safe'
        if sys.argv[1:]==['--mac-check']:self.name+=str(os.getpid())
        self.server=QLocalServer(app)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        self.connections=set()
        self.pending=[]
        self.timer=QTimer(app)
        self.timer.timeout.connect(self.dispatch)
        self.mutex=mac_support.lock(self.name)
        self.secondary=self.mutex is None
        if not self.secondary:QLocalServer.removeServer(self.name)

    def enter(self,paths):
        if self.secondary:
            sock=QLocalSocket()
            until=time.monotonic()+25
            while time.monotonic()<until:
                sock.connectToServer(self.name,QIODevice.ReadWrite)
                if sock.waitForConnected(350):
                    sock.write(json.dumps([os.path.abspath(p) for p in paths],ensure_ascii=False).encode()+b'\n')
                    sock.flush()
                    if sock.waitForReadyRead(25000) and bytes(sock.readAll())==b'OK':
                        sock.disconnectFromServer()
                        return False
                    break
                sock.abort()
                time.sleep(.06)
            QMessageBox.warning(None,'Xiaofan PDF Editor','已有窗口正在启动或暂时无响应，请稍后重试。\nThe editor is starting or busy. Please try again.')
            return False
        if not self.server.listen(self.name):
            QMessageBox.warning(None,'Xiaofan PDF Editor',self.server.errorString())
            return False
        self.server.newConnection.connect(self.accept)
        return True

    def accept(self):
        while self.server.hasPendingConnections():
            sock=self.server.nextPendingConnection()
            self.connections.add(sock)
            sock.disconnected.connect(lambda s=sock:self.connections.discard(s))
            sock.readyRead.connect(lambda s=sock:self.receive(s))
            sock.disconnected.connect(sock.deleteLater)
            self.receive(sock)

    def receive(self,sock):
        if sock.bytesAvailable()>1024*1024:
            sock.abort();return
        if not sock.canReadLine():return
        try:paths=json.loads(bytes(sock.readLine()))
        except (ValueError,UnicodeError):return
        if not isinstance(paths,list) or not all(isinstance(p,str) for p in paths):return
        sock.write(b'OK');sock.flush()
        self.pending.append(paths)
        if not self.timer.isActive():self.timer.start(10)

    def dispatch(self):
        if getattr(self,"dispatching",False):return
        if not self.pending:
            self.timer.stop()
            return
        if not getattr(self.app,'mainWin',None):return
        w=self.app.mainWin
        dialog=self.app.activeModalWidget()
        paths=self.pending[0]
        if dialog and paths:
            # Let an idle conversion dialog unwind before opening the PDF.
            # Never interrupt a worker, file picker, password or save prompt.
            from office_ui import Convert
            if (isinstance(dialog,Convert) and dialog.w is w and not dialog.busy
                    and not dialog.ocr_entry and all(Path(p).suffix.casefold()=='.pdf' for p in paths)):
                dialog.reject()
            self.timer.start(120)
            return
        self.timer.stop()
        self.pending.pop(0)
        target=dialog or w.window()
        if target.isMinimized():target.showNormal()
        target.raise_();target.activateWindow()
        if paths:
            self.dispatching=True
            try:
                docs=getattr(self.app,'documents',None)
                if docs:docs.open_external(paths)
                else:w.open_files(paths)
            finally:self.dispatching=False
        if self.pending:self.timer.start(10)

import output_paths
"""Local image recompression. Keep text, links and annotations in the PDF."""
from io import BytesIO
from pathlib import Path
import sys, tempfile
import mac_support as win32crypt
from PySide6.QtCore import QProcess,QTimer
from PySide6.QtWidgets import QProgressBar, QDoubleSpinBox
import languages
from languages import ui_text
from pdfops import protect
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QDialog, QComboBox, QLabel,
                               QVBoxLayout, QPushButton, QFileDialog)

TEXT = {
'zh':'压缩 PDF|轻度|均衡|更小|降低图片清晰度，保留文字层|未变小，仍可保存副本|拖动预览中的水印定位',
'en':'Compress PDF|Light|Balanced|Smaller|Reduces image detail, keeps text|No reduction. You can still save a copy.|Drag the watermark in the preview',
'ja':'PDF 圧縮|軽度|標準|強め|画像の画質を下げ、文字を保持|縮小なし。コピー保存可能|プレビューの透かしをドラッグ',
'ko':'PDF 압축|약하게|균형|강하게|이미지 품질 저하, 텍스트 유지|감소 없음. 사본 저장 가능|미리보기에서 워터마크 드래그',
'de':'PDF komprimieren|Leicht|Ausgewogen|Kleiner|Bildqualität sinkt, Text bleibt|Keine Verkleinerung. Kopie möglich.|Wasserzeichen in der Vorschau ziehen',
'fr':'Compresser le PDF|Léger|Équilibré|Fort|Qualité d’image réduite, texte conservé|Aucun gain. Copie possible.|Déplacer le filigrane dans l’aperçu',
'it':'Comprimi PDF|Leggera|Bilanciata|Forte|Qualità immagini ridotta, testo intatto|Nessuna riduzione. Copia possibile.|Trascina la filigrana nell’anteprima',
'pt':'Comprimir PDF|Leve|Equilibrada|Forte|Reduz detalhes das imagens, mantém texto|Sem redução. Pode salvar uma cópia.|Arraste a marca de água na prévia',
'es':'Comprimir PDF|Leve|Equilibrada|Fuerte|Reduce la calidad de imagen, conserva el texto|Sin reducción. Puede guardar una copia.|Arrastre la marca en la vista previa',
'ru':'Сжать PDF|Слабое|Среднее|Сильное|Снижает качество изображений, сохраняет текст|Размер не уменьшился. Можно сохранить копию.|Перетащите водяной знак на образце',
    'zh_TW': '壓縮 PDF|輕度|均衡|更小|降低圖片清晰度，保留文字層|未變小，仍可儲存副本|拖動預覽中的水印定位',
    'ar': 'ضغط PDF|خفيف|موزون|أصغر|يقلل من تفاصيل الصورة، ويحافظ على النص|لا يوجد تقليل. يمكنك ما زال حفظ نسخة.|اسحب العلامة المائية في المعاينة',
}
PRESETS = [(180,85), (135,70), (96,50)]

def labels():
    return TEXT[languages.code].split('|')

TARGET = {
 'zh':('目标大小','已达到目标','未达到目标，显示本次最小结果'),
 'en':('Target size','Target met','Above target. Smallest result shown'),
 'ja':('目標サイズ','目標達成','未達成。最小結果を表示'),
 'ko':('목표 크기','목표 달성','목표 초과. 가장 작은 결과'),
 'de':('Zielgröße','Ziel erreicht','Ziel überschritten. Kleinstes Ergebnis'),
 'fr':('Taille cible','Objectif atteint','Cible dépassée. Résultat minimal'),
 'it':('Dimensione obiettivo','Obiettivo raggiunto','Limite superato. Risultato minimo'),
 'pt':('Tamanho desejado','Meta atingida','Acima da meta. Menor resultado'),
 'es':('Tamaño objetivo','Objetivo logrado','Supera el límite. Resultado mínimo'),
 'ru':('Целевой размер','Цель достигнута','Лимит превышен. Наименьший результат'),
    'zh_TW': ('目標大小', '已達到目標', '未達到目標，顯示本次最小結果'),
    'ar': ('الحجم المستهدف', 'تم الوصول إلى الحجم المستهدف', 'فوق الحجم المستهدف. يتم عرض النتيجة الأصغر'),
}
START=dict(zh_TW='確定壓縮',ar='بدء الضغط',zh='确定压缩',en='Start compression',ja='圧縮を開始',ko='압축 시작',de='Komprimierung starten',
           fr='Lancer la compression',it='Avvia compressione',pt='Iniciar compressão',
           es='Iniciar compresión',ru='Начать сжатие')

def fit(raw, count, password, limit, progress=lambda n:None):
    # Return lossless output whenever it fits. Otherwise compare actual final
    # bytes (including encryption) and always work from the original stream.
    best = encode(raw, 0, count, password)
    if len(best) <= limit:
        return best
    attempt = 0
    def probe(dpi, quality):
        nonlocal best, attempt
        attempt += 1
        progress(attempt)
        data = encode(raw, 1, count, password, settings=(dpi, quality))
        size = len(data)
        if (len(best) > limit and size < len(best)) or len(best) < size <= limit:
            best = data
        return size <= limit

    def refine(lo, hi, settings):
        while lo <= hi and not (limit * .99 <= len(best) <= limit):
            mid = (lo + hi) // 2
            if probe(*settings(mid)):
                lo = mid + 1
            else:
                hi = mid - 1

    # At native resolution try fine JPEG quality increments first.
    if probe(0, 100):
        return best
    if probe(0, 85):
        refine(86, 99, lambda q: (0, q))
    else:
        # Find the largest useful resolution before sacrificing more detail.
        refine(48, 600, lambda dpi: (dpi, 85))
        if len(best) > limit:
            refine(48, 84, lambda q: (48, q))
            if len(best) > limit:
                refine(10, 47, lambda q: (48, q))
    return best

def encode(raw, level, count, password, report=lambda n:None, settings=None):
    from pypdf import PdfWriter
    import pypdfium2
    if level:
        import pymupdf
        dpi, quality = settings or PRESETS[level-1]
        with pymupdf.open(stream=raw, filetype='pdf') as doc:
            report(1)
            if settings and dpi:
                # Average subsampling only has coarse scale factors. Bicubic
                # permits intermediate sizes, particularly for scanned pages.
                mu = pymupdf.mupdf
                opts = mu.PdfImageRewriterOptions()
                for prefix in ('color_lossy','color_lossless','gray_lossy','gray_lossless'):
                    for key, value in (('subsample_method', mu.FZ_SUBSAMPLE_BICUBIC),
                                       ('subsample_to', dpi), ('subsample_threshold', dpi+1),
                                       ('recompress_method', mu.FZ_RECOMPRESS_JPEG),
                                       ('recompress_quality', str(quality))):
                        setattr(opts, prefix+'_image_'+key, value)
                doc.rewrite_images(options=opts, bitonal=False)
            else:
                doc.rewrite_images(dpi_threshold=round(dpi*1.15), dpi_target=dpi,
                                   quality=quality, bitonal=False)
            report(2)
            data = doc.tobytes(garbage=4, deflate=True, use_objstms=1)
    else:
        writer = PdfWriter(clone_from=BytesIO(raw))
        report(1)
        for page in writer.pages:
            page.compress_content_streams(level=9)
        report(2)
        writer.compress_identical_objects()
        buf = BytesIO()
        writer.write(buf)
        data = min(raw, buf.getvalue(), key=len)
    report(3)
    data = protect(data, password)
    with pypdfium2.PdfDocument(data, password=password or None) as doc:
        if len(doc) != count:
            raise ValueError(ui_text('页数校验失败'))
    return data

def worker(directory):
    root=Path(directory)
    try:
        level,count,*limit=map(int,(root/'job').read_text().split())
        password=win32crypt.CryptUnprotectData((root/'secret').read_bytes(),None,None,None,1)[1].decode()
        raw=(root/'input').read_bytes()
        if password:raw=win32crypt.CryptUnprotectData(raw,None,None,None,1)[1]
        if level==4:
            (root/'stage1').touch()
            data=fit(raw,count,password,limit[0],lambda i:(root/f'try{i}').touch())
            (root/'stage3').touch()
        else:data=encode(raw,level,count,password,lambda n:(root/f'stage{n}').touch())
        (root/'result').write_bytes(data)
        return 0
    except Exception as exc:
        (root/'error').write_text(str(exc)[:300],encoding='utf8')
        return 1

STAGES=dict(zh_TW='準備檔案|壓縮內容|產生副本|驗證檔案',ar='تحضير الملف|ضغط المحتوى|إنشاء نسخة|التحقق من الملف',zh='准备文件|压缩内容|生成副本|校验文件',en='Preparing|Compressing|Writing|Checking',ja='準備|圧縮中|書き込み|検証',ko='준비|압축|저장|확인',de='Vorbereiten|Komprimieren|Schreiben|Prüfen',fr='Préparation|Compression|Écriture|Vérification',it='Preparazione|Compressione|Scrittura|Verifica',pt='Preparando|Comprimindo|Gravando|Verificando',es='Preparando|Comprimiendo|Guardando|Verificando',ru='Подготовка|Сжатие|Запись|Проверка')

def choose_copy(w, raw):
    t = labels()
    dialog = QDialog(w)
    dialog.setWindowTitle(t[0])
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(24,24,24,24)
    layout.setSpacing(14)
    mode = QComboBox()
    mode.addItem(ui_text('无损优化'))
    for name,(dpi,q) in zip(t[1:4],PRESETS):
        mode.addItem(f'{name}   ·   {dpi} dpi   /   JPEG {q}')
    texts=TARGET[languages.code]
    mode.addItem(texts[0]+' (MB)')
    target=QDoubleSpinBox()
    target.setRange(0.01,99999.99)
    target.setDecimals(2)
    target.setSingleStep(0.1)
    target.setSuffix(' MB')
    target.setValue(max(.01,round(len(raw)/2000000,2)))
    target.hide()
    info = QLabel()
    info.setTextFormat(Qt.PlainText)
    go = QPushButton(ui_text('另存为')+'…')
    progress=QProgressBar()
    progress.setRange(0,0)
    progress.setStyleSheet('QProgressBar{background:#eaeafa;border:0;border-radius:4px;height:8px} QProgressBar::chunk{background:#6929d8;border-radius:4px}')
    cancel=QPushButton(ui_text('取消'))
    cancel.clicked.connect(dialog.reject)
    for item in (mode,target,info,progress,go,cancel):layout.addWidget(item)
    dialog.setMinimumWidth(410)
    info.setWordWrap(True)
    info.setMinimumHeight(72)
    progress.hide()
    stages=STAGES[languages.code].split('|')
    result=None
    job=None
    go.setObjectName('primary')
    go.setDefault(True)
    cancel.setAutoDefault(False)
    target.setKeyboardTracking(True)
    poll=QTimer(dialog)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root=Path(tmp)
        def phase():
            stage=max([n for n in (1,2,3) if (root/f'stage{n}').exists()] or [0])
            if mode.currentIndex()==4:
                n=len(list(root.glob('try*')))
                info.setText(f'{len(raw)/1e6:.3f} MB → ≤ {target.value():.2f} MB\n{stages[stage]}…  '+(f'× {n}' if n else ''))
            else:info.setText(f'{stage+1}/4    {stages[stage]}…')
        def stop():
            nonlocal job
            poll.stop()
            old,job=job,None
            if old:
                if old.state()!=QProcess.NotRunning:
                    old.kill()
                    old.waitForFinished(2000)
                old.deleteLater()
        def done(proc,code):
            nonlocal result
            if proc is not job:return
            poll.stop()
            progress.hide()
            mode.setEnabled(True)
            target.setEnabled(True)
            go.setEnabled(True)
            try:
                if code:
                    error=root/'error'
                    raise ValueError(error.read_text('utf8') if error.exists() else proc.errorString())
                result=(root/'result').read_bytes()
                size=len(result)
                info.setText((t[4] if mode.currentIndex() else mode.currentText())+
                             f'\n\n{len(raw)/1024:,.1f} KB → {size/1024:,.1f} KB\n'+
                             (t[5] if size>=len(raw) else f'−{1-size/len(raw):.1%}'))
                if mode.currentIndex()==4:
                    ok=size<=round(target.value()*1e6)
                    info.setText(f'{len(raw)/1e6:.3f} MB → {size/1e6:.4f} MB\n'+
                                 texts[1 if ok else 2]+'\n'+t[4])
                go.setText(ui_text('另存为')+'…')
            except Exception as exc:
                result=None
                info.setText(str(exc))
        def start():
            nonlocal job
            if result is not None:
                dialog.accept()
                return
            stop()
            mode.setEnabled(False)
            target.setEnabled(False)
            go.setEnabled(False)
            progress.show()
            info.setText('1/4    '+stages[0]+'…')
            try:
                if not (root/'input').exists():
                    secret=w.password or ''
                    def seal(data):return win32crypt.CryptProtectData(data,'',None,None,None,1)
                    (root/'secret').write_bytes(seal(secret.encode()))
                    (root/'input').write_bytes(seal(raw) if secret else raw)
                for name in ('stage1','stage2','stage3','result','error'):
                    (root/name).unlink(missing_ok=True)
                for marker in root.glob('try*'):marker.unlink(missing_ok=True)
                (root/'job').write_text(f'{mode.currentIndex()} {len(w.pages)} {round(target.value()*1e6)}')
                job=QProcess(dialog)
                job.finished.connect(lambda code,status,p=job:done(p,code))
                job.errorOccurred.connect(lambda err,p=job:done(p,1) if err==QProcess.FailedToStart else None)
                args=[] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))]
                poll.start(100)
                job.start(sys.executable,args+['--compress-worker',tmp])
            except Exception as exc:
                update()
                info.setText(str(exc))
        def update(*args):
            nonlocal result
            stop()
            result=None
            progress.hide()
            mode.setEnabled(True)
            target.setEnabled(True)
            go.setEnabled(True)
            go.setText(START[languages.code])
            custom=mode.currentIndex()==4
            target.setVisible(custom)
            goal=f' → ≤ {target.value():.2f} MB' if custom else ''
            info.setText(f'{len(raw)/1e6:.3f} MB'+goal+'\n'+(t[4] if mode.currentIndex() else mode.currentText()))
        poll.timeout.connect(phase)
        target.valueChanged.connect(update)
        mode.currentIndexChanged.connect(update)
        go.clicked.connect(start)
        update()
        accepted=dialog.exec()
        stop()
        dialog.deleteLater()
    if accepted and result:
        path = output_paths.save_file(w,t[0],w.filename+ui_text('_压缩.pdf'),'PDF (*.pdf)')[0]
        if path:
            return path,result




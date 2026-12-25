from languages import ui_text
from pathlib import Path
import json,sys

def work(folder):
    root=Path(folder)
    reply=root/'result.json'
    try:
        opts=json.loads((root/'task.json').read_text('utf8'))
        if opts['kind']=='orient':
            import pymupdf as mu
            from auto_turn import correction
            angles=[]
            with mu.open(root/'input.pdf') as doc:
                for i,page in enumerate(doc):
                    (root/'status').write_text(f'{i+1}/{len(doc)}',encoding='utf8')
                    angles.append(correction(page))
            reply.write_text(json.dumps(dict(angles=angles)),encoding='utf8')
            return 0
        if opts['kind']=='scan_edit':
            from scan_detect import detect
            reply.write_text(json.dumps(dict(lines=detect(root/'input.pdf'))),encoding='utf8')
            return 0
        dst=root/opts['dest']
        def step(i,total):
            (root/'status').write_text(f'{i+1}/{total}',encoding='utf8')
        if opts['importing']:
            from office_native import publish
            used=publish(opts['source'],dst,opts['fit'],opts.get('engine','auto'))
            from pypdf import PdfReader
            n=len(PdfReader(dst).pages)
            if not n:raise ValueError(ui_text('Office 没有输出可见页面。'))
            result={'engine':used,'pages':n,'images':0}
        else:
            from office_export import convert
            data=(root/'input.pdf').read_bytes()
            reader=None
            searchable=opts['kind']=='searchable'
            if searchable or (opts['kind'] in ('word','excel') and opts['editable'] and not opts.get('fixed') and opts.get('ocr',True)):
                from ocr_local import Reader
                reader=Reader(fast=opts.get('fast',False))
            if searchable:
                reader.searchable(data,dst,step)
                images=0
            else:
                images=convert(data,dst,opts['kind'],opts['editable'],step,opts.get('fixed',False),reader)
            result={'pages':opts['count'],'images':images,'ocr':reader.stats if reader else None}
        reply.write_text(json.dumps(result),encoding='utf8')
    except Exception as e:
        reply.write_text(json.dumps({'error':str(e) or type(e).__name__}),encoding='utf8')
        return 1
    return 0

if __name__=='__main__':sys.exit(work(sys.argv[1]))

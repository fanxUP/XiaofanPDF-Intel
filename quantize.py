"""Run in a new working folder with the three original recognition models in it."""
from pathlib import Path
base=Path.cwd()
(base/'ocr_models').mkdir(exist_ok=True)
import onnx,numpy as np
from onnx import numpy_helper as nh,helper
for name in ['eslav_PP-OCRv5_rec_mobile.onnx', 'korean_PP-OCRv5_rec_mobile.onnx', 'PP-OCRv6_rec_small.onnx']:
 f=base/name
 m=onnx.load(f);g=m.graph
 print(f.name,m.opset_import[0].version)
 prefix=[]
 for w in list(g.initializer):
    if w.data_type!=1 or len(w.dims)<2 or np.prod(w.dims)<1024:continue
    a=nh.to_array(w)
    axis=(1 if a.ndim==2 else 0)
    scale=np.maximum(np.max(np.abs(a),axis=tuple(i for i in range(a.ndim) if i!=axis),keepdims=True)/127,1e-12).astype('float32')
    q=np.rint(a/scale).clip(-127,127).astype('int8')
    inputs=[w.name+'__'+s for s in ['q','scale','zp']]
    g.initializer.remove(w)
    if m.opset_import[0].version<13:
        g.initializer.extend([nh.from_array(q,inputs[0]),nh.from_array(scale,inputs[1])])
        prefix.append(helper.make_node('Cast',[inputs[0]],[inputs[2]],to=1))
        prefix.append(helper.make_node('Mul',[inputs[2],inputs[1]],[w.name]))
        continue
    for v,n in zip((q,scale.ravel(),np.zeros(scale.size,'int8')),inputs):g.initializer.append(nh.from_array(v,n))
    prefix.append(helper.make_node('DequantizeLinear',inputs,[w.name],axis=axis))
 nodes=list(g.node);del g.node[:];g.node.extend(prefix+nodes)
 onnx.checker.check_model(m)
 onnx.save(m,'ocr_models/'+{'PP-OCRv6':'multi','korean':'ko','eslav':'ru'}[f.name.split('_')[0]]+'.onnx')

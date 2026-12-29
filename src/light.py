"""只从冷启动 16 页做静态校准，跳过检测头，保护类别与回归输出。"""
from evaluate import *
import onnx
from onnxruntime.quantization import quantize_static,QuantType,QuantFormat,CalibrationDataReader
class Reader(CalibrationDataReader):
    def __init__(self):self.ids=iter(dataset('B0')['pages'])
    def get_next(self):
        i=next(self.ids,None)
        return {'images':tensor(getim(i))} if i else None
def quant(v):
    orig=M/v/'det.onnx';target=M/v/'int8.onnx'
    skip=[n.name for n in onnx.load(str(orig)).graph.node if '/model.22/' in n.name]
    quantize_static(onnx.load(str(orig)),str(target),Reader(),quant_format=QuantFormat.QDQ,per_channel=True,
                    op_types_to_quantize=['Conv'],nodes_to_exclude=skip,activation_type=QuantType.QUInt8,weight_type=QuantType.QInt8)
    pipe=Pipeline(v,True);p=read(D/'plan.json')
    met={s:summary({i:page_stats(i,pipe.detect(getim(i)),s) for i in p[s]}) for s in ('val','test')}
    met.update(before=orig.stat().st_size,after=target.stat().st_size,sha=sha(target),ocr=(M/v/'rec.onnx').stat().st_size)
    write(R/v/'quant.json',met);print(met)
if __name__=='__main__':
    v=read(R/'frozen.json')['default'];quant(v);bench(v,R,True)



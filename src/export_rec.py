"""将 PP-OCRv3 英文分支的 Paddle 参数映射到等价的 ONNX opset 17 图。
仅支持本项目网络。每次导出都与原生 Paddle 的验证样本逐元素对照。
"""
from recognize import *
import onnx,onnxruntime as ort
from onnx import helper as H,numpy_helper
def export(v):
    m=recmodel(v)
    w={k:p.numpy() for k,p in m.state_dict().items()};nodes=[];init=[]
    def const(a):
        key='c'+str(len(init));init.append(numpy_helper.from_array(np.asarray(a),name=key));return key
    def op(kind,*ins,**kw):
        out='v'+str(len(nodes));nodes.append(H.make_node(kind,list(ins),[out],**kw));return out
    def fc(x,k):return op('Add',op('MatMul',x,const(w[k+'.weight'])),const(w[k+'.bias']))
    def norm(x,k,e=1e-5):return op('LayerNormalization',x,const(w[k+'.weight']),const(w[k+'.bias']),epsilon=e)
    def swish(x):return op('Mul',x,op('Sigmoid',x))
    def conv(x,k,stride=(1,1),group=1,neck=False):
        # 推理中 BN 可吸收到卷积的权重、偏置。
        t=w[k+('.conv.weight' if neck else '._conv.weight')];pad=t.shape[-1]//2
        bn=k+('.norm.' if neck else '._batch_norm.')
        scale=w[bn+'weight']/np.sqrt(w[bn+'_variance']+1e-5)
        tw=const(t*scale[:,None,None,None]);tb=const(w[bn+'bias']-scale*w[bn+'_mean'])
        y=op('Conv',x,tw,tb,pads=[pad]*4,strides=list(stride),group=group)
        return swish(y) if neck else op('HardSwish',y)
    def reshape(x,shape):return op('Reshape',x,const(np.array(shape,np.int64)))
    def trans(x,*p):return op('Transpose',x,perm=list(p))
    x=conv('image','backbone.conv1',(2,2))
    for i in range(13):
        k=f'backbone.block_list.{i}';dw=k+'._depthwise_conv'
        stride=(2,1) if i in (3,5,11) else (1,2) if i==12 else (1,1)
        x=conv(x,dw,stride,w[dw+'._conv.weight'].shape[0])
        if i in (11,12):
            z=op('GlobalAveragePool',x)
            for j in [1,2]:
                a=k+f'._se.conv{j}';z=op('Conv',z,const(w[a+'.weight']),const(w[a+'.bias']))
                if j==1:z=op('Relu',z)
            x=op('Mul',x,op('HardSigmoid',z,alpha=0.1666667,beta=0.5))
        x=conv(x,k+'._pointwise_conv')
    base=op('AveragePool',x,kernel_shape=[2,2],strides=[2,2])
    p='head.ctc_encoder.encoder.'
    def layer(x,n):return conv(x,p+'conv'+str(n),neck=True)
    x=trans(reshape(layer(layer(base,1),2),[0,120,-1]),0,2,1)
    for i in range(2):
        k=p+f'svtr_block.{i}.'
        t=trans(reshape(fc(norm(x,k+'norm1'),k+'mixer.qkv'),[0,-1,3,8,15]),2,0,3,1,4)
        q,key,value=[op('Gather',t,const(np.int64(j)),axis=0) for j in range(3)]
        att=op('Softmax',op('MatMul',op('Mul',q,const(np.float32(15**-.5))),trans(key,0,1,3,2)),axis=-1)
        y=reshape(trans(op('MatMul',att,value),0,2,1,3),[0,-1,120])
        x=op('Add',x,fc(y,k+'mixer.proj'))
        x=op('Add',x,fc(swish(fc(norm(x,k+'norm2'),k+'mlp.fc1')),k+'mlp.fc2'))
    z=reshape(trans(norm(x,p+'norm',1e-6),0,2,1),[0,120,1,-1])
    y=layer(layer(op('Concat',base,layer(z,3),axis=1),4),'1x1')
    out=op('Softmax',fc(trans(reshape(y,[0,64,-1]),0,2,1),'head.ctc_head.fc'),axis=2)
    graph=H.make_graph(nodes,'PP-OCRv3-CTC',[H.make_tensor_value_info('image',1,['n',3,48,320])],
        [H.make_tensor_value_info(out,1,['n',40,97])],init)
    model=H.make_model(graph,opset_imports=[H.make_opsetid('',17)],ir_version=9)
    onnx.checker.check_model(model);dst=M/v/'rec.onnx';onnx.save(model,str(dst))
    opt=ort.SessionOptions();opt.intra_op_num_threads=2
    engine=ort.InferenceSession(str(dst),opt,providers=['CPUExecutionProvider'])
    i=read(D/'plan.json')['val'][0];im=getim(i)
    sample=np.stack([resize(crop(im,b['xyxy'])) for b in items(i,'val')[:6]])
    with paddle.no_grad():ref=m(paddle.to_tensor(sample)).numpy()
    pred=engine.run(None,{'image':sample})[0];delta=float(np.max(abs(ref-pred)))
    print(v,delta,decode(ref),decode(pred),flush=True)
    if delta>.001 or decode(ref)!=decode(pred):raise ValueError('export mismatch')
    write(R/v/'equivalence.json',dict(val=i,max_abs=delta,paddle=decode(ref),onnx=decode(pred)))
if __name__=='__main__':
    for v in sys.argv[1:]:export(v)


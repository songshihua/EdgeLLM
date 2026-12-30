"""Inspect trusted GGUF v3 little-endian files, without loading the weights."""
import argparse
import collections
import math
import struct
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"QwenEdge"))
from edge import core

SIZES={0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}
TYPES={0:"F32",1:"F16",2:"Q4_0",3:"Q4_1",6:"Q5_0",7:"Q5_1",8:"Q8_0",10:"Q2_K",
       11:"Q3_K",12:"Q4_K",13:"Q5_K",14:"Q6_K",15:"Q8_K",30:"BF16"}


def inspect(path):
    with path.open("rb") as f:
        def num(fmt="I"):
            return struct.unpack("<"+fmt,f.read(struct.calcsize("<"+fmt)))[0]

        def string():
            return f.read(num("Q")).decode()

        def skip(k,count=1):
            if k in SIZES:
                f.seek(SIZES[k]*count,1)
            elif k==8:
                for _ in range(count):
                    f.seek(num("Q"),1)
            elif k==9:
                for _ in range(count):
                    skip(num(),num("Q"))
            else:
                raise ValueError(k)

        if f.read(4)!=b"GGUF" or num()!=3:
            raise ValueError("仅支持 GGUF v3 小端格式")
        n,fields=num("Q"),num("Q")
        align=32
        for _ in range(fields):
            key=string()
            kind=num()
            if key=="general.alignment" and kind==4:
                align=num()
            else:
                skip(kind)
        tensors=[]
        for _ in range(n):
            name=string()
            elements=math.prod(num("Q") for _ in range(num()))
            kind=num()
            offset=num("Q")
            tensors.append((offset,name,elements,TYPES.get(kind,str(kind))))
        start=math.ceil(f.tell()/align)*align
    tensors.sort()
    size=path.stat().st_size
    stats=collections.defaultdict(lambda:[0,0,0])
    params=0
    for i,(off,name,numel,dtype) in enumerate(tensors):
        end=tensors[i+1][0] if i+1<n else size-start
        span=end-off
        if span<=0:
            raise ValueError("异常张量偏移")
        s=stats[dtype]
        s[0]+=1
        s[1]+=numel
        s[2]+=span
        params+=numel
        if name in ("token_embd.weight","output.weight"):
            print(name,dtype,numel,span)
    print(path.name, "header",start,"bytes",size,"elements",params,"file bpw",round(size*8/params,3))
    print("type   tensors     elements   bytes_with_padding")
    for key,(count,numel,span) in sorted(stats.items()):
        print(f"{key:7} {count:6} {numel:13} {span:14}")
    print()


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("models",nargs="+")
    for key in p.parse_args().models:
        inspect(core.model(key,True) if key in core.NAMES else Path(key))

#!/usr/bin/env python3
"""Render the male Hanzi deck with Qwen3-TTS 0.6B CustomVoice (Uncle_Fu)."""
import argparse
import re
import subprocess
from pathlib import Path
import numpy as np
import torch
from qwen_tts import Qwen3TTSModel
from render_audio import ROOT, tasks

# Use unambiguous homophones for standalone character readings supplied by
# the course. These change the renderer input, not the displayed vocabulary.
READINGS = {
    "shi2": "十", "shou3": "手", "chi4": "赤", "bi3": "笔",
    "shen2": "神", "xing4": "性", "ji1": "机", "pu2": "葡",
}
APPROVED = {
    "v3/male/word/shi4": "shi4.mp3",
    "v3/male/word/shi2": "shi2.mp3",
    "v3/male/sentence/2-3": "teacher.mp3",
}
def clip_info(rel, z, groups):
    key=rel.rsplit("/", 1)[-1]
    z=READINGS.get(key,z)
    z=z.replace("Linghe","灵和").replace("330ml","三百三十毫升").replace("500ml","五百毫升")
    return z if z[-1] in "。？！" else z + "。", sum(map(len,groups))

def clean(w, sr, n, allow_split=False):
    w=np.asarray(w,dtype=np.float32)
    if not np.isfinite(w).all(): raise ValueError("nonfinite")
    h=sr//100
    signal=w[:len(w)//h*h].reshape(-1,h)
    if not len(signal): raise ValueError("empty")
    energy=(signal**2).mean(axis=1)
    high=np.flatnonzero(energy>=max(.0017**2,energy.max()*.0006))
    if not len(high): raise ValueError("silent")
    maxgap=13 if n==1 else 25
    groups=np.split(high,np.flatnonzero(np.diff(high)>maxgap)+1)
    major=high if allow_split and n>1 else max(groups,key=lambda a:energy[a].sum())
    start=max(0,int(major[0])*h-3*h)
    end=min(len(w),(int(major[-1])+1)*h+4*h)
    wave=w[start:end].copy()
    span=(int(major[-1])-int(major[0])+1)/100
    coverage=energy[major].sum()/max(.000001,energy[high].sum())
    nbig=sum(1 for g in groups if energy[g].sum()>.07*energy[high].sum())
    if coverage<.75 and nbig>1: raise ValueError(f"separate speech or noises ({span:.2f}s)")
    if n==1 and not .24<=span<=1.22: raise ValueError(f"single-syllable duration ({span:.2f}s)")
    if n>1 and not .12*n<=span<=1.00*n+.6: raise ValueError(f"phrase duration ({span:.2f}s)")
    head=min(sr//100,len(wave)//6)
    tail=min(sr//66,len(wave)//6)
    wave[:head]*=.5-.5*np.cos(np.linspace(0,np.pi,head))
    wave[-tail:]*=.5+.5*np.cos(np.linspace(0,np.pi,tail))
    gain=min(.86/np.max(abs(wave)),.084/max(.001,np.sqrt(np.mean(wave**2))))
    return np.pad(wave*gain,(sr*55//1000,sr*145//1000)),span

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model-dir",type=Path,required=True)
    p.add_argument("--output-dir",type=Path,required=True)
    p.add_argument("--approved-dir",type=Path)
    p.add_argument("--batch",type=int,default=12)
    p.add_argument("--match",default="")
    p.add_argument("--seed-offset",type=int,default=0)
    p.add_argument("--force",action="store_true")
    p.add_argument("--threads",type=int,default=6)
    args=p.parse_args()
    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    pending=[]
    for v,rel,zh,groups in tasks():
        if v!="male" or not re.search(args.match,rel): continue
        target=args.output_dir/(rel+".mp3")
        if target.exists() and not args.force: continue
        target.parent.mkdir(parents=True,exist_ok=True)
        if args.approved_dir and rel in APPROVED:
            target.write_bytes((args.approved_dir/APPROVED[rel]).read_bytes())
            print("READY",rel,"approved",flush=True)
        else:
            prompt,n=clip_info(rel,zh,groups)
            if n==1 and args.seed_offset:
                endings={100:"！",200:"",300:"，",400:"。",500:"！"}
                prompt=prompt.rstrip("。？！") + endings.get(args.seed_offset,"。")
            pending.append((rel,prompt,n,target))
    if not pending:return
    print(f"Loading Qwen for {len(pending)} recordings",flush=True)
    model=Qwen3TTSModel.from_pretrained(str(args.model_dir.resolve()),device_map="cpu",dtype=torch.bfloat16,attn_implementation="sdpa")
    pending.sort(key=lambda i:i[2])
    for count,i in enumerate(range(0,len(pending),args.batch)):
        part=pending[i:i+args.batch]
        torch.manual_seed(1234+args.seed_offset+count)
        nmax=max(x[2] for x in part)
        max_steps=min(110,27+7*nmax)
        if nmax==1 and args.seed_offset in (100,200):
            max_steps=29
        print("BATCH",i,"n",len(part),"tokens",max_steps,flush=True)
        waves,sr=model.generate_custom_voice(
            text=[x[1] for x in part],language="Chinese",speaker="Uncle_Fu",
            do_sample=True,subtalker_dosample=True,max_new_tokens=max_steps,
            temperature=.66,subtalker_temperature=.8)
        for (rel,z,n,target),w in zip(part,waves,strict=True):
            try:
                wave,span=clean(w,sr,n)
            except ValueError as e:
                print("REVIEW",rel,z,str(e),flush=True)
                continue
            temp=target.with_suffix(".tmp")
            subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-f","f32le","-ar",str(sr),"-ac","1",
              "-i","pipe:0","-codec:a","libmp3lame","-b:a","56k","-f","mp3",str(temp)],
              input=wave.astype("<f4").tobytes(),check=True)
            temp.replace(target)
            print("READY",rel,f"{span:.2f}s",flush=True)
if __name__=="__main__":
    main()

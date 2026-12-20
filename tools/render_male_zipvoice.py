#!/usr/bin/env python3
"""Evaluate alternate clean dubs using only the approved synthetic male reference."""
from argparse import ArgumentParser
from pathlib import Path
import re,sys,subprocess
import numpy as np
import sherpa_onnx as s
from render_audio import tasks
from render_male_audio import clean,clip_info,APPROVED
def main():
 p=ArgumentParser(description=__doc__)
 p.add_argument('--models',type=Path,required=True)
 p.add_argument('--reference',type=Path,required=True,help='Approved synthetic Uncle_Fu recording only')
 p.add_argument('--output-dir',type=Path,required=True)
 p.add_argument('--match',default='')
 p.add_argument('--reference-text',default='我是老师。')
 p.add_argument('--speed',type=float,default=.81)
 p.add_argument('--steps',type=int,default=8)
 p.add_argument('--threads',type=int,default=4)
 p.add_argument('--alternate-reading',action='store_true')
 p.add_argument('--allow-phrase-pauses',action='store_true')
 args=p.parse_args()
 d=next(args.models.glob('sherpa-onnx-zipvoice-distill-int8-*'))
 model=s.OfflineTtsZipvoiceModelConfig(tokens=str(d/'tokens.txt'),encoder=str(d/'encoder.int8.onnx'),
    decoder=str(d/'decoder.int8.onnx'),vocoder=str(args.models/'vocos_24khz.onnx'),
    data_dir=str(d/'espeak-ng-data'),lexicon=str(d/'lexicon.txt'))
 tts=s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(zipvoice=model,num_threads=args.threads)))
 ref=np.frombuffer(subprocess.check_output(['ffmpeg','-nostdin','-v','error','-i',str(args.reference),'-ar','24000','-ac','1','-f','f32le','pipe:1']),'<f4')
 cfg=s.GenerationConfig()
 cfg.reference_audio=ref
 cfg.reference_sample_rate=24000
 cfg.reference_text=args.reference_text
 cfg.speed=args.speed
 cfg.num_steps=args.steps
 for v,rel,z,groups in tasks():
    if v!='male' or not re.search(args.match,rel) or rel in APPROVED:continue
    p=args.output_dir/(rel+'.mp3')
    if p.exists():continue
    p.parent.mkdir(parents=True,exist_ok=True)
    z,n=clip_info(rel,z,groups)
    if args.alternate_reading:
       alt={"xiao3":"晓。","zi3":"籽。","gen4":"亘。","ma5":"嘛。","ne5":"呢？","me5":"么？","sheng1":"声。","pu2":"菩。","ri4":"日！"}
       z=alt.get(rel.rsplit("/",1)[-1],z)
    speech=tts.generate(text=z,config=cfg)
    try: w,span=clean(np.asarray(speech.samples),speech.sample_rate,n,args.allow_phrase_pauses)
    except ValueError as e: print("REVIEW",rel,e,flush=True);continue
    tmp=p.with_suffix('.tmp')
    subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-f','f32le','-ar',str(speech.sample_rate),'-ac','1',
      '-i','pipe:0','-c:a','libmp3lame','-b:a','56k','-f','mp3',str(tmp)],input=w.astype('<f4').tobytes(),check=True)
    tmp.replace(p)
    print("READY",rel,z,n,f"{span:.2f}s",flush=True)
if __name__=='__main__': main()

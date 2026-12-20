"""Build local voice candidates from the three non-compilation WAVs. Run from the workspace root."""
import os
os.environ.update(OMP_NUM_THREADS="2",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="2",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1")
from pathlib import Path
import numpy as np, soundfile as sf
from scipy import signal
files={p.name[:2]:p for p in sorted(Path('队长素材').glob('*.wav'))}
def mono16(x):
 return signal.resample_poly(x.mean(axis=1),160,441).astype(np.float32)
def db(pow):
 return 10*np.log10(np.maximum(pow,1e-12))
def timecode(s):
 return '%02d:%05.2f'%(s//60,s%60)

import types,sys,importlib.util
fw=importlib.util.find_spec('faster_whisper')
pkg=types.ModuleType('faster_whisper')
pkg.__path__=list(fw.submodule_search_locations);sys.modules['faster_whisper']=pkg
from faster_whisper.vad import get_speech_timestamps
import json
out=Path('Live2DPet/data/voice/capitano')
clips=out/'candidates'
clips.mkdir(exist_ok=True,parents=True)
rows=[]
for k in ['01','02','04']:
 with sf.SoundFile(files[k]) as f: assert f.samplerate==44100 and f.channels==2
 blocks=[(mono16(x),signal.resample_poly((x[:,0]-x[:,1])*.5,160,441)) for x in sf.blocks(files[k],blocksize=441000,dtype='float32')]
 a,b=map(np.concatenate,zip(*blocks));del blocks
 stamps=get_speech_timestamps(a,threshold=.55,min_speech_duration_ms=240,min_silence_duration_ms=300,speech_pad_ms=0)
 def level(x):return db(np.mean(x*x))
 groups=[]
 def emit(s,e):
  if e-s<2.5*16000 or e-s>10.5*16000:return
  st=s/16000-.145; en=e/16000+.195
  src,_=sf.read(files[k],start=round(st*44100),stop=round(en*44100),dtype='float32')
  audio=signal.resample_poly(src.mean(axis=1),320,441)
  audio=signal.sosfilt(signal.butter(2,42,'highpass',fs=32000,output='sos'),audio)
  audio*=.76/max(abs(audio).max(),.02)
  audio[:256]*=np.linspace(0,1,256);audio[-256:]*=np.linspace(1,0,256)
  name='cap_'+k+'_%06d.wav'%round(st*100)
  sf.write(clips/name,audio,32000,subtype='PCM_16')
  rows.append(dict(wav=name,src=k,start=round(st,3),end=round(en,3),duration=round(en-st,3)))
 for i,item in enumerate(stamps):
  s,e=item['start'],item['end']
  if s<4800 or e+4800>=len(a):continue
  vol=level(a[s:e]); side=level(b[s:e])-vol
  gap=max(level(a[s-4250:s-1450]),level(a[e+1450:e+4250]))
  if side>-28 or vol-gap<19 or vol<-46 or (k=='01' and s<240*16000):continue
  if groups and (s-groups[-1][1])<=16000*.91 and e-groups[-1][0]<=16000*7.75 and level(a[groups[-1][1]+1200:s-1000])<vol-19:
   groups[-1][1]=e
  else:groups.append([s,e])
 for s,e in groups:emit(s,e)
 if k=='02':
  ref=next(i for i in stamps if abs(i['start']/16000-321.54)<.1)
  if not any(abs(r['start']-321.395)<.08 and r['src']=='02' for r in rows):emit(ref['start'],ref['end'])
 print(k,len(rows),sum(r['duration'] for r in rows),flush=True)
 del a,b
(out/'candidates.json').write_text(json.dumps(rows,indent=1),encoding='utf-8')

import torch
torch.set_num_threads(3)
from transformers import WhisperProcessor,WhisperForConditionalGeneration
folder=next(Path('Live2DPet/.gpt_sovits/hf_cache/hub/models--openai--whisper-base/snapshots').iterdir())
pre=WhisperProcessor.from_pretrained(str(folder),local_files_only=True)
model=WhisperForConditionalGeneration.from_pretrained(str(folder),local_files_only=True, use_safetensors=True).eval()

from opencc import OpenCC
conv=OpenCC('t2s')
device='cuda' if torch.cuda.is_available() else 'cpu'
if device=='cuda':model=model.to(device).half()
print(device,flush=True)
for i in range(0,len(rows),6):
 batch=rows[i:i+6]
 waves=[sf.read(clips/r['wav'],dtype='float32')[0][::2].copy() for r in batch]
 inputs=pre(waves,sampling_rate=16000,return_tensors='pt',return_attention_mask=True)
 with torch.inference_mode():
  seq=model.generate(inputs.input_features.to(device,dtype=model.dtype),attention_mask=inputs.attention_mask.to(device),language='zh',task='transcribe',num_beams=3,max_new_tokens=80)
 for r,t in zip(batch,pre.batch_decode(seq,skip_special_tokens=True)):
  r['text']=conv.convert(t).strip().replace(' ','').replace('|','')
  print(r['wav'],r['text'],flush=True)
 (out/'asr.json').write_text(json.dumps(rows,ensure_ascii=False,indent=1),encoding='utf-8')

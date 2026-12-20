"""Local transcription and acoustic checks for matched audition pairs. No audio upload."""
import os
os.environ.update(OMP_NUM_THREADS="2",OPENBLAS_NUM_THREADS="2",MKL_NUM_THREADS="2",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1")
from compare_clarity import measure,root as base,work
import sys
import numpy as np,soundfile as sf,torch,torchaudio
torch.set_num_threads(2)

repo=base/'.gpt_sovits/GPT-SoVITS-main'
data=base/'data/voice/capitano'
sys.path.append(str(repo/'GPT_SoVITS/eres2net'))
from ERes2NetV2 import ERes2NetV2
import kaldi as K
model=ERes2NetV2(baseWidth=24,scale=4,expansion=4)
model.load_state_dict(torch.load(repo/'GPT_SoVITS/pretrained_models/sv/pretrained_eres2netv2w24s4ep4.ckpt',map_location='cpu',weights_only=True))
device='cuda' if torch.cuda.is_available() else 'cpu'
model.eval().to(device)
emb=torch.stack([torch.load(p,map_location='cpu',weights_only=True).reshape(-1).float() for p in (repo/'logs/capitano_ft/7-sv_cn').glob('*.pt')])
norm=torch.nn.functional.normalize
emb=norm(emb)
mean=norm(emb.mean(0,keepdim=True))
print('train distance scores',np.percentile((emb@mean.T).numpy(),[2,10,50,90]))
import json
cache=work/'checks.json'
checks=json.loads(cache.read_text(encoding="utf8")) if cache.is_file() else {}
files=[*sorted((data/'samples').glob('sample*.wav')),*sorted(work.glob('*.wav'))]
pending=[p for p in files if p.stem not in checks or checks[p.stem].get('time')!=p.stat().st_mtime_ns]
waves=[]
for p in pending:
 y,sr=sf.read(str(p),dtype='float32')
 if y.ndim>1:y=y.mean(1)
 x=torchaudio.functional.resample(torch.from_numpy(y[None,:]),sr,16000)
 with torch.inference_mode():
  f=K.fbank(x,num_mel_bins=80,sample_frequency=16000,dither=0)
  v=norm(model.forward3(f[None,:].to(device)).float()).cpu()
 checks[p.stem]=dict(time=p.stat().st_mtime_ns,stats=measure(p).tolist(),score=round(float((v@mean.T)[0,0]),3),peak=round(float(np.max(np.abs(y))),3))
 waves.append(x[0].numpy())

if pending:
 del model
 from transformers import WhisperProcessor, WhisperForConditionalGeneration
 folder=next((base/'.gpt_sovits/hf_cache/hub/models--openai--whisper-base/snapshots').iterdir())
 pre=WhisperProcessor.from_pretrained(str(folder),local_files_only=True)
 model=WhisperForConditionalGeneration.from_pretrained(str(folder),local_files_only=True,use_safetensors=True).eval().to(device)
 if device=='cuda':model.half()
 for i in range(0,len(waves),6):
  features=pre(waves[i:i+6],sampling_rate=16000,return_tensors='pt',return_attention_mask=True)
  with torch.inference_mode():
   seq=model.generate(features.input_features.to(device,dtype=model.dtype),attention_mask=features.attention_mask.to(device),language='zh',task='transcribe',num_beams=3,max_new_tokens=55)
  for p,txt in zip(pending[i:i+6],pre.batch_decode(seq,skip_special_tokens=True)):
   item=checks[p.stem]
   item['asr']=txt
   print(p.stem, ' '.join('%4.1f'%item['stats'][j] for j in [0,2,4,7]),item['score'],txt,flush=True)
 cache.write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf8')

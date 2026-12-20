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

import torch
torch.set_num_threads(3)
from transformers import WhisperProcessor,WhisperForConditionalGeneration
folder=next(Path('Live2DPet/.gpt_sovits/hf_cache/hub/models--openai--whisper-base/snapshots').iterdir())
pre=WhisperProcessor.from_pretrained(str(folder),local_files_only=True)
model=WhisperForConditionalGeneration.from_pretrained(str(folder),local_files_only=True, use_safetensors=True).eval()

for p in sorted(Path('Live2DPet/data/voice/capitano/verification').glob('sample*.wav')):
 y,sr=sf.read(p,dtype='float32')
 y=signal.resample_poly(y,16000,sr)
 inputs=pre(y,sampling_rate=16000,return_tensors='pt',return_attention_mask=True)
 with torch.inference_mode(): 
  t=model.generate(inputs.input_features,attention_mask=inputs.attention_mask,language='zh',task='transcribe',num_beams=2,max_new_tokens=55)
 print(p.name,pre.batch_decode(t,skip_special_tokens=True)[0],flush=True)

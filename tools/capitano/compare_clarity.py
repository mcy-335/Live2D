"""Rank candidate takes consistently. Periodicity is a screening aid, not a listening score."""
import os
os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
import sys,json
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy import signal
from scipy.fft import rfft, irfft

root=Path(__file__).resolve().parents[2]
data=root/'data/voice/capitano'
work=data/'clarity'
def db(x): return 10*np.log10(np.maximum(x,1e-12))
def measure(path):
    x, sr=sf.read(path)
    assert sr==32000 and x.ndim==1
    y=signal.resample_poly(x,1,2)
    y=signal.sosfilt(signal.butter(3,[51,4900],btype='bandpass',fs=16000,output='sos'),y)
    frames=np.lib.stride_tricks.sliding_window_view(y,1024)[::160]
    frame_power=np.mean(frames**2,axis=1)
    frames=frames[frame_power>np.percentile(frame_power,90)*.065]
    win=np.hanning(1024)
    spec=np.abs(rfft(frames*win,n=2048))**2
    r=irfft(spec)[:,:300]
    w=irfft(np.abs(rfft(win,n=2048))**2)[:300]
    r=(r/np.maximum(r[:,0:1],1e-14))/(w/w[0])
    lag=np.arange(300)
    peaks=(r>=np.roll(r,1,1))&(r>np.roll(r,-1,1))&(lag>=77)&(lag<290)
    best=np.argmax(np.where(peaks,r-.06*np.log2((lag+1)/110),-1e3),axis=1)
    v=r[np.arange(len(best)),best].clip(.01,.998)
    pitch=16000/np.maximum(best,1)
    voiced=(v>.34)&(best>0)
    periodicity=db(v/(1-v))
    tonal=periodicity[voiced]
    midtones=pitch[voiced]
    if len(midtones)<3: raise ValueError(path)
    band=lambda a,b: spec[:,int(a/7.8125):int(b/7.8125)].sum(axis=1)
    # upper-mid / low-mid energy of the voiced part, plus poorly periodic frame fraction
    edge=db(band(1700,4500))-db(band(120,1600))
    return np.array([np.median(midtones), np.percentile(midtones,20), np.median(tonal),
                     np.percentile(tonal,25),np.mean((v<.6)|(best==0))*100,
                     np.median(edge[voiced]),db(np.mean(x*x)), len(x)/sr])
def describe(x):
    return ' '.join('%5.1f'%a for a in x)
if __name__=='__main__':
    print('      pitch    p20   per   q25  weak%   edge    dB   sec')
    if 'scan' in sys.argv:
        rows=json.loads((data/'asr.json').read_text(encoding='utf8'))
        lines={t.split('|')[0]:t.split('|')[-1] for t in (data/'capitano.list').read_text(encoding='utf8').splitlines()}
        scores={i:measure(data/'candidates'/r['wav']) for i,r in enumerate(rows) if r['wav'] in lines and 3.2<=r['duration']<=7}
        print('med  ',describe(np.median(list(scores.values()),axis=0)))
        def rank(i):
            f,l,h,q,p,e,*_=scores[i]
            return h+.8*q-.085*p-.1*abs(f-105)-.1*max(0,75-l)-.07*abs(e+16)
        for i in sorted(scores,key=rank,reverse=True)[:18]:
            print('%3d  '%i,describe(scores[i]),lines[rows[i]['wav']])
    for p in [data/'reference.wav',*sorted((data/'samples').glob('sample*.wav')),*sorted(work.glob('*.wav'))]:
        print(p.stem,describe(measure(p)))

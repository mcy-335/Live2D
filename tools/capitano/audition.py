"""Compare local SoVITS checkpoints on a disposable port, independent of the running pet."""
import asyncio, copy, io, json, os, socket, sys, time, wave
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'backend'))
os.environ['FEIYUE_PET_HOME']=str(root/'petdata')
import server, store, voice, http_clients

data=root/'data/voice/capitano'
out=data/'clarity'
out.mkdir(exist_ok=True)
lines={t.split('|')[0]:t.split('|')[-1] for t in (data/'capitano.list').read_text(encoding='utf8').splitlines()}
rows=json.loads((data/'asr.json').read_text(encoding='utf8'))
texts=json.loads((data/'samples/sentences.json').read_text(encoding='utf8'))
texts+=['慢慢来，今天已经做得很好了。','这么晚了，还没有休息吗？']
def reference(i):
    if i==144:
        return data/'reference.wav','我从不以自身的善恶为标准来进行评判。'
    name=rows[i]['wav']
    return data/'candidates'/name, lines[name]

def checkpoint(epoch):
    if epoch==8:return data/'voice.pth'
    return root/f'.gpt_sovits/GPT-SoVITS-main/SoVITS_weights_v2ProPlus/capitano_ft_e{epoch}_s{epoch*35}.pth'
async def main():
    cfg=copy.deepcopy(store.DEFAULT_CONFIG)
    settings=cfg['gpt_sovits']
    settings.update(store.get_profile('capitano')['voice'])
    jobs=[tuple(map(int,a.split(','))) for a in sys.argv[1:]]
    if not jobs:
        jobs=[(e,i,2) for e in (8,4,2) for i in (144,127,8,42,36,10,7,34)]
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    endpoint=f'http://127.0.0.1:{port}'
    settings.update(endpoint=endpoint,startup_wait=260,warm_mode='on_demand')
    current=None
    try:
        for e,i,n in jobs:
            path=out/f'e{e}_{i:03d}_s{n}.wav'
            if path.exists():continue
            weight=checkpoint(e)
            assert weight.is_file() and e in (8,6,4,2)
            if current is None:
                settings['sovits_weights_path']=str(weight)
            elif current!=e:
                # Never call this on a user endpoint. Require the private child to be alive.
                child=voice.runtime.child
                assert child is not None and child.poll() is None and voice.runtime.port==port
                client=await http_clients.local.get()
                r=await client.get(endpoint+'/set_sovits_weights',params={'weights_path':str(weight)})
                if r.status_code!=200:raise RuntimeError(r.text[:400])
            current=e
            ref,text=reference(i)
            settings.update(ref_audio=str(ref), prompt_text=text, seed=380+n)
            print('render',path.name,text,flush=True)
            raw=b''.join([b async for b in voice.audio_chunks(cfg,texts[n-1],streaming=n!=3 and n!=1)])
            with wave.open(io.BytesIO(raw)) as w:
                assert (w.getnchannels(),w.getsampwidth(),w.getframerate())==(1,2,32000)
            assert raw[36:40]==b'data' and len(raw)%2==0
            pcm=raw[44:]
            assert 64000<len(pcm)<18*64000
            tmp=path.with_suffix('.tmp')
            with wave.open(str(tmp),'wb') as w:
                w.setparams((1,2,32000,0,'NONE','not compressed'))
                w.writeframes(pcm)
            tmp.replace(path)
            print('done',round(len(pcm)/64000,2),flush=True)
    finally:
        await voice.runtime.close()
        await http_clients.close()
if __name__=='__main__':asyncio.run(main())

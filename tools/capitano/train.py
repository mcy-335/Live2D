"""Prepare an isolated v2ProPlus experiment and train only the acoustic model."""
import json,os,sys,shutil,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[2]
out=root/'data/voice/capitano'
base=root/'.gpt_sovits'
repo=base/'GPT-SoVITS-main'
exp='capitano_ft'
logs=repo/'logs'/exp
logs.mkdir(parents=True,exist_ok=True)
(logs/'logs_s2_v2ProPlus').mkdir(exist_ok=True)
(repo/'SoVITS_weights_v2ProPlus').mkdir(exist_ok=True)
rows=json.loads((out/'asr.json').read_text(encoding='utf8'))
assert len(rows)==177 and rows[144]['wav']=='cap_02_032139.wav'
# Omit uncertain transcriptions and disjoint dialogue. Keep the prompt out of training.
skip={0,1,13,22,23,31,38,39,40,41,44,47,49,56,58,65,72,73,79,87,88,91,92,93,97,99,103,104,106,107,108,120,125,131,133,143,144,152,162,163,173,176}
fix={
2:'你和我的几位同僚打过交道。对你，我听说了不少。',
3:'在纳塔如今的局面中，我怀抱诚意，请求与你进行一次正式会面。',
4:'届时我会讲述我的动机，以及为何我对火神玛薇卡抱有怀疑。',
6:'记住，不要让任何人知道。我不想再引发额外的冲突。',
8:'公子告诉我，你们对未知充满热情，勇于涉险。',
11:'我久闻你在各个国家的战绩。',12:'但你也绝非蛮不讲理之人。',
16:'万一有什么差错，纳塔，甚至整个提瓦特。',18:'即便是现有计划失败，也能让纳塔延续下去的方法。',
26:'但既然在争斗中落败，我不应该再去打神之心的主意。',
30:'有些不该留在外面的东西仍在徘徊。',32:'不可恋战，优先传递信息。',
34:'没想到你的障眼小把戏真的起到了作用。',36:'走在森林里，难免遇到野兽。',
46:'我不认为舍弃同伴是战士应有的行为。',51:'因为我是坎瑞亚的幸存者。我亲眼见到过深渊带来的恐惧与绝望。',
52:'我的家人，我的故乡，我的战友与同胞。',53:'都在深渊的侵袭中永远地消失了。',
54:'这种刻骨铭心的痛苦，哪怕是五百年的岁月。',55:'有过相似经历的你，玛薇卡。',
60:'既然欧洛伦也继承了属于英雄的记忆。',62:'在这期间，我和我所率领的愚人众都会向你们提供帮助。',
63:'在获取神之心这条路走不通之后。',64:'我开始让愚人众在整个纳塔寻找替代方案，也让欧洛伦帮了些忙。',
70:'在深渊魔物肆虐并彻底失控之后。',71:'我带着仅剩的小队成员且战且退，来到了纳塔。',
74:'作为军人，既然参战，就要尽力争胜。',76:'所以那时候我就决定要帮助纳塔。',
81:'他所背负的仇恨与苦难要远深于我。',82:'基于我原来的身份，我不愿意伤害你。',
85:'至于戴因使用了什么办法延缓肉体的衰老，我也不清楚。',
89:'我的目标只有神之心。',94:'谨代表我个人为这片土地的胜利送上敬意。',
98:'据我所知，死之执政一定会索求对等的代价。',101:'为了众多无家可归的灵魂。',102:'为了纳塔的希望，我需要你的协助。',
109:'所以只用于情况严重的伤员。',110:'不会轻易动摇，不会丧失战意。',
111:'正因如此，当他的精神被深渊引入岔路，也很难恢复正常。',
112:'既然已经达成合作，这就是我应尽之事。',114:'之后，我目睹了纳塔人对抗深渊的惨烈战争。',
115:'纵有许多不成熟的地方，他们依然是可靠的战士。',116:'为了守护自己的同胞，他们顽强地克服心中的恐惧，将生死置之度外。',
117:'我为坎瑞亚的荣光而战，他们同样为了自己的国家。',121:'过去的名字承载着故乡的荣光，也凝聚了纳塔的荣耀。',
122:'然而我既没有带领士兵重返故乡。',123:'也没能帮纳塔彻底战胜深渊。无需安慰。',
124:'此前种种，还是继续封存在历史中比较好。',126:'他曾是深受士兵信任的军医，也是我十分倚重的副官。',
127:'我们也曾面临与今日相似的情况。',128:'无休止的对深渊作战，让士兵们的精神受到了影响。',
129:'甚至酿成过自相残杀的惨剧。',130:'为了在短时间内研发出治愈精神创伤的药物，古瑟雷德不惜用自己来做实验。',
134:'深渊为这片土地带来了太多灾难。',135:'我衷心希望战争能早日结束。你比我预想得更加敏锐。',
138:'我不愿谈论古瑟雷德，只是因为这是我个人的隐私。',
140:'虽然纳塔的生灵已经度过了最大的危机，但此地的灵魂依然没有得到平静。',
141:'这便是我仍想去为之努力的事。如果你们有别的问题，我可以予以解答。',
142:'在神明所构建的庭院中。',145:'他令我和我的同胞陷入痛苦，却是不争的事实。',
147:'死之执政能自由定义死亡的形态。',148:'她的力量本身即是某种规则。',149:'面对这种无可匹敌的力量，我们都难免陷入绝望之中。',
150:'我从不相信世上有无法更改的命运，有不可反抗的死亡。',151:'在最后时刻来临之前，我们都必须拼尽全力挣扎。',
153:'正事要紧，就先聊到这里了。',154:'玛薇卡，我理解你的想法。',
157:'这是你开创的未来，它要走向何方，还需要你去引导和定义。',158:'你的生命不该绝于此处。',
159:'而死亡，就是我想要抵达的终点。',160:'我一路走来，就是希望以我的死亡为他们叩开地脉的大门。',
164:'在五百年前的灾难中，无家可归的灵魂实在太多。',165:'还有许许多多纳塔人的生命都在这里。',
166:'但如果我成为地脉的主人，和夜神融为一体。',168:'多亏了这位死之执政的力量，我拥有不死诅咒，也就是绝对的生命。',
169:'这种诅咒的目的在于让我们亲眼见证所爱之物的消亡。',170:'以及经受肉体的无尽折磨。',
171:'大家对于五大罪人利用深渊力量这件事毫不知情，我也是其中之一。',
172:'等我把生命献给夜神，你就见证了死亡的发生。',174:'它甚至可能动摇这个世界的理之根基。',
175:'就算是崇高的死之执政也无法承担这种后果。'}
lines=[];duration=0
for i,row in enumerate(rows):
 if i in skip:continue
 txt=fix.get(i,row['text']).replace('500','五百').replace(',','，').replace('?','？')
 if txt[-1] not in '。！？':txt+='。'
 lines.append(f"{row['wav']}|capitano|zh|{txt}")
 duration+=row['duration']
print(len(lines),duration,flush=True)
lst=out/'capitano.list'
lst.write_text('\n'.join(lines)+'\n',encoding='utf8')
shutil.copyfile(out/'candidates'/rows[144]['wav'],out/'reference.wav')
params=json.loads((base/'train_s2.json').read_text(encoding='utf8'))
params['data']['exp_dir']=params['s2_ckpt_dir']='logs/'+exp
params['name']=exp
params['train'].update(epochs=8,save_every_epoch=2,log_interval=25,batch_size=4)
cfg=out/'train.json'
cfg.write_text(json.dumps(params,indent=2),encoding='utf-8')
pre='GPT_SoVITS/pretrained_models/'
env=dict(os.environ)
env.update(OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',PYTHONUTF8='1',PYTHONIOENCODING='utf-8',PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(repo)+os.pathsep+str(repo/'GPT_SoVITS'),PATH=str(base/'bin')+os.pathsep+env['PATH'],MPLCONFIGDIR=str(root/'petdata/mpl-cache'),inp_text=str(lst),inp_wav_dir=str(out/'candidates'),exp_name=exp,opt_dir='logs/'+exp,i_part='0',all_parts='1',is_half='True',version='v2ProPlus',bert_pretrained_dir=pre+'chinese-roberta-wwm-ext-large',cnhubert_base_dir=pre+'chinese-hubert-base',sv_path=pre+'sv/pretrained_eres2netv2w24s4ep4.ckpt')
def run(name,*args):
 print('Starting',name,flush=True)
 with (out/(name+'.log')).open('ab') as log:
  subprocess.run([sys.executable,'-s','-u',*args],env=env,cwd=repo,stdout=log,stderr=subprocess.STDOUT,check=True)
for label,script,subdir in [('text','1-get-text','3-bert'),('hubert','2-get-hubert-wav32k','4-cnhubert'),('sv','2-get-sv','7-sv_cn')]:
 if len(list((logs/subdir).glob('*.pt')))<len(lines):
  run(label,'GPT_SoVITS/prepare_datasets/'+script+'.py')
 if label=='text':
  txt=(logs/'2-name2text-0.txt').read_text(encoding='utf8')
  assert len(txt.strip().splitlines())==len(lines),label
  (logs/'2-name2text.txt').write_text(txt,encoding='utf8')
 else: assert len(list((logs/subdir).glob('*.pt')))==len(lines),label
run('training',str(Path(__file__).with_name('single_process.py').resolve()),'-c',str(cfg))
print('Finished',flush=True)

# GPT-SoVITS 环境说明

项目已自带可用的 `.gpt_sovits/`（约 11.6GB），一般不需要重装。这里记录搭建方式和踩过的坑。

## 当前结构

```
.gpt_sovits/
  venv/                       Python 3.12 虚拟环境（torch 2.7.1+cu118 + GPT-SoVITS 依赖）
  GPT-SoVITS-main/            官方仓库 main 分支源码
    GPT_SoVITS/configs/tts_infer_pet.yaml   本项目使用的 v2ProPlus 推理配置
    GPT_SoVITS/pretrained_models/           权重与前端模型
  requirements-win3.txt       实际使用的依赖列表（已做兼容性调整）
  constraints.txt             torch/torchaudio 版本锁定
data/voice/gpt_sovits/
  reference_003.wav          当前参考音频（3.8 秒）
  reference_013.wav          旧参考音频（7.25 秒，会触发参考文本复读）
  raw_zh/                    73 条中配语音 + 文本
  samples/                   试听文件
```

## 搭建步骤（实际执行过的流程）

1. 下载官方仓库 main 分支源码（zip），解压到 `.gpt_sovits/GPT-SoVITS-main`。
2. 用本机 Python 3.12 建 venv：`python -m venv .gpt_sovits\venv`。
3. 安装 GPU 版 PyTorch（CUDA 11.8，RTX 4060 可用）：
   ```powershell
   .gpt_sovits\venv\Scripts\python.exe -m pip install torch==2.7.1+cu118 torchaudio==2.7.1+cu118 `
     --index-url https://mirrors.nju.edu.cn/pytorch/whl/cu118
   ```
4. 依赖来自官方 `requirements-py312-win-flash_attention/requirements_py312_win_cu118_china.txt`，
   为适配本机做了以下调整（结果在 `requirements-win3.txt`）：
   - 去掉 `flash-attn`、`triton-windows`（非必需加速组件；同时避免 pip 把 CUDA torch 换成 CPU 版 torch）；
   - 去掉 `openai-whisper`（当前推理/训练流程不需要，且它在 Python 3.12 下构建失败）；
   - `--index-url` 改用清华 PyPI 镜像（官方文件中的北大镜像返回 403）。
   - 安装时加了 `constraints.txt` 锁定 `torch==2.7.1+cu118` / `torchaudio==2.7.1+cu118`，
     并使用 `--use-deprecated=legacy-resolver`（新解析器会长时间回溯 split-lang/torchmetrics）。
5. 修了三个依赖兼容问题：
   - `transformers 4.57.6` 要求 `tokenizers>=0.22.0,<=0.23.0`，固定安装 `tokenizers==0.22.2`。
   - `split-lang` 2.1.1 调用 `fast_langdetect.detect(..., model="full")`，而 GPT-SoVITS 要求
     `fast_langdetect<1`（实际装的 0.3.2 不支持 `model` 参数）→ 固定 `split-lang==2.0.0` 并安装 `wordfreq`。
   - 额外安装 `mecab-python3==1.0.12` 和 `ipadic==1.0.0`：`split-lang` 2.0.0 会用 wordfreq 比较日文词频，
     Windows 下缺少 `MeCab` 时，部分长句/带数字的文本会报 `No module named 'MeCab'`。
   - 语言检测首次使用时会下载 `lid.176.bin`（125MB），现在已缓存在
     `GPT_SoVITS/pretrained_models/fast_langdetect/lid.176.bin`。
6. 额外数据：把 `nltk_data.zip` 解压到 venv 根目录；把 `open_jtalk_dic_utf_8-1.11.tar.gz`
   解压到 venv 的 `site-packages/pyopenjtalk/`；把 `G2PWModel.zip` 解压到 `GPT_SoVITS/text/`。
7. 权重（来自 hf-mirror）：
   - `lj1995/GPT-SoVITS`：`chinese-hubert-base`、`chinese-roberta-wwm-ext-large`、
     `s1v3.ckpt`、`v2Pro/s2Gv2ProPlus.pth`、`v2Pro/s2Dv2ProPlus.pth`、
     `sv/pretrained_eres2netv2w24s4ep4.ckpt`
   - `XXXXRT/GPT-SoVITS-Pretrained`：`G2PWModel.zip`、`open_jtalk_dic_utf_8-1.11.tar.gz`、`nltk_data.zip`
   - 以上文件已放在 `GPT_SoVITS/pretrained_models/` 对应位置，无需再下载。

## 推理配置

`GPT_SoVITS/configs/tts_infer_pet.yaml`：

```yaml
custom:
  bert_base_path: GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large
  cnhuhbert_base_path: GPT_SoVITS/pretrained_models/chinese-hubert-base
  device: cuda
  is_half: true
  t2s_weights_path: GPT_SoVITS/pretrained_models/s1v3.ckpt
  version: v2ProPlus
  vits_weights_path: GPT_SoVITS/pretrained_models/v2Pro/s2Gv2ProPlus.pth
```

启动：

```powershell
cd .gpt_sovits\GPT-SoVITS-main
..\venv\Scripts\python.exe api_v2.py -a 127.0.0.1 -p 9880 -c GPT_SoVITS\configs\tts_infer_pet.yaml
```

桌宠桌面版会在 `data/config.json` 的 `gpt_sovits.enabled=true` 且角色 `voice.provider=gpt_sovits` 时
自动启动它；`启动网页版.cmd` 也会启动它。接口是 OpenAI 无关的自定义 API：`POST http://127.0.0.1:9880/tts`，
请求字段见 `api_v2.py` 顶部注释，本项目的调用封装在 `backend/voice.py` 的 `gpt_sovits_bytes()` 里。

## 本项目的额外修复

- `GPT_SoVITS/TTS_infer_pack/TextPreprocessor.py`：LangSegmenter 返回空列表时退化为整段处理；
  分段里没有有效 phones 时跳过；全部为空时抛出“请输入有效文本”。
  这修掉了 2026-12-17 23:22 日志里的 `torch.cat(): expected a non-empty list of Tensors`
  （当时旧后端会因此回退到 Edge TTS，现在 Edge TTS 已删除）。
- `backend/voice.py`：送给 GPT-SoVITS 前清掉 emoji、Markdown 记号和其他不支持的符号；
  首次调用失败会用“只保留汉字、字母、数字、逗号、句号”的简化文本重试；纯符号/emoji 回复不强行配音（文字照常显示）。
- TTS 采样参数改用 v2ProPlus 默认值：`top_k=15`、`top_p=1.0`、`temperature=1.0`、`repetition_penalty=1.35`。
  默认值下语音长度正常；之前配置的 10 / 0.9 / 0.7 会让语音拖长约 3~4 倍。
- 参考音频内容泄漏：最初用的 013 参考片段（`reference_013.wav`，7.25 秒）会让 GPT-SoVITS 在每段目标语音前
  复读参考文本的最后一句“做不到的人反而活得比较开心”（TTS 返回的是 HTTP 200，不是回退）。
  用 ASR 对比测试后，改用 003 参考片段（`reference_003.wav`，3.8 秒，“孩子们在做什么？算了，由他们去吧。”），
  多组随机种子/文本都不再复读；`prompt_text` 同步更新。旧 013 参考保留作备份。
  `prompt_text` 留空（无参考文本模式）同样不会复读，但参考语气会变弱，可作为备用方案。

## 实测数据（本机 RTX 4060 8G）

- GPT-SoVITS 服务冷启动约 30 秒；首次 TTS 请求当时包含下载 125MB 语言检测模型，耗时约 42 秒；
- 采样参数修正后，预热短句约 2~6 秒（8 秒音频约 3~4 秒生成；长句 16 秒音频约 5 秒生成）；
- 最新桌宠冷启动自检（占位回复 + GPT-SoVITS HTTP 200）37.7 秒；
  更早磁盘/显卡繁忙时测过 130~144 秒；
- 输出为 32kHz WAV，已接入桌宠口型与表情链路。

## 注意

- 旧的 Edge TTS + RVC 方案已经按用户要求彻底删除（`.rvc`、RVC 模型/索引、相关脚本与设置项均已移除）。
  现在 GPT-SoVITS 是唯一的语音方案；如果 GPT-SoVITS 不可用，聊天仍会显示文字，只是没有语音。
- 本配置关闭了 `speed_factor`（1.0）以外的用途；如果以后要变速，需要把 `ffmpeg.exe` 放到
  `GPT_SoVITS-main/runtime/ffmpeg.exe`（代码里的 `FFMPEG_EXE` 路径）。
- 如果以后重新安装依赖，请保留 `requirements-win3.txt` 与 `constraints.txt` 里的版本修正，
  尤其是 `torch`、`tokenizers`、`split-lang`。
- 角色语音素材来自 BWiki，请仅用于个人桌宠，不要分发。

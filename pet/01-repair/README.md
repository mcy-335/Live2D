# 绯月桌宠（Live2DPet）

把「绯月 Studio」里的阿蕾奇诺 Live2D 模型改造成了桌面桌宠。语音使用 **GPT-SoVITS 中配（黄莺）克隆**，
旧的 Edge TTS + RVC 方案已彻底移除。

- 透明、无边框、置顶的桌面窗口，左键拖动人物，滚轮缩放，透明区域点击穿透
- 文字聊天 + GPT-SoVITS 语音回复，播放时自动驱动口型
- 回复携带情绪标签，自动切换 Live2D 表情
- 人设、开场白、DeepSeek API Key、模型可在桌宠「设置」里改
- 对话记忆存在本机，可一键清空

![预览](docs/预览.png)

## 快速开始

1. 双击 `FeiyuePet.exe`（或 `绯月桌宠.exe`、`启动绯月桌宠.cmd`）。
   桌宠会自动在后台启动：
   - Python 后端 `backend\server.py`（127.0.0.1:18753）
   - GPT-SoVITS API `api_v2.py`（127.0.0.1:9880，用 `.gpt_sovits\venv`，GPU）
2. 点底部齿轮，即可填 **DeepSeek API Key**（当前已配置过，可留空不改）、改人设和开场白。
3. 在输入框里打字，按 Enter 发送。

**首次启动稍慢**：GPT-SoVITS 要加载模型。最新一次自检从双击到完成第一句语音约 **38 秒**，
磁盘/杀毒/显卡繁忙时可能到 **1~2 分钟**；加载后每句通常 **2~6 秒**（短句更快）。

需要：64 位 Windows 10/11、Microsoft Edge WebView2 运行时、本机 Python（`pythonw.exe` 在 PATH）、
支持 CUDA 11.8 的 NVIDIA 驱动。后端依赖在 `backend/lib`；GPT-SoVITS 环境在 `.gpt_sovits`（约 11.6GB）。
数据目录默认是 `%LOCALAPPDATA%\FeiyuePet`，不可写时会自动改用可执行文件旁的 `petdata\`。

不想用桌面窗口也可以双击 `启动网页版.cmd`，用浏览器打开 `http://127.0.0.1:18753/?pet=1`。

## 操作

| 操作 | 说明 |
|---|---|
| 左键拖动人物 | 移动桌宠窗口，位置会记住 |
| 滚轮 | 缩放人物 |
| 底部输入框 | 打字聊天；Enter 发送 |
| 齿轮按钮 | 设置：名字 / 人设 / 开场白 / DeepSeek Key / 模型 |
| 右键人物或托盘图标 | 和绯月说话、打开设置、窗口置顶、整窗点击穿透、隐藏到托盘、退出 |
| 点击穿透 | 鼠标在人物和聊天栏上可点击；移到透明区域自动穿透，也可在托盘菜单手动整窗穿透 |
| 托盘图标双击 | 显示 / 隐藏桌宠 |

设置里不再有 TTS 引擎、TTS 音色、语速/RVC 等选项：GPT-SoVITS 已经是唯一的语音方案。

## 语音链路

```
文字 → DeepSeek（人设 system prompt + 最近 16 条记忆）
     → 解析 [emotion=xxx] 标签 → 台词
     → GPT-SoVITS（v2ProPlus，参考音频克隆）
     → 返回 WAV，前端播放并用 AnalyserNode 驱动 ParamMouthOpenY
```

- 情绪标签可选值：`neutral / happy / sad / angry / surprised / focused / soft_smile / wink`，
  映射在 `data/characters/feiyue/character.json` 的 `emotions` 字段。
- GPT-SoVITS 不可用时：回复文字仍会显示，但没有语音；原因写在 `data/backend.log`。
- 送到 GPT-SoVITS 前的文本会清掉 emoji、Markdown 记号和 TTS 不支持的符号；纯符号/emoji 回复只显示文字、不配音。
- 没有配置 DeepSeek Key 时用占位回复。

## 人设与配置

| 位置 | 内容 |
|---|---|
| `data/characters/feiyue/character.json` | 名字、开场白、system prompt、情绪→表情映射、temperature、记忆条数 |
| `data/config.json` | DeepSeek Key / 模型 / 地址，`gpt_sovits` 段（参考音频、参考文本、采样参数等） |
| `data/memory/chat.sqlite3` | 对话记忆（首次聊天时创建） |
| `data/backend.log` | 后端日志 |

环境变量 `DEEPSEEK_API_KEY` 会覆盖配置文件里的 Key。Key 明文保存在本机 `data/config.json`，不要把这个文件发给别人。

## GPT-SoVITS 音色

- 中配（黄莺）语音来自 BWiki「阿蕾奇诺语音」页面：已下载 73 条（约 12.7 分钟）到
  `data/voice/gpt_sovits/raw_zh/`，并保存逐条文本。仅用于个人桌宠，请勿分发。
- 参考音频：`data/voice/gpt_sovits/reference_003.wav`（3.8 秒，取自「闲聊·家庭」），
  参考文本“孩子们在做什么？算了，由他们去吧。”同步在 `data/config.json` 的 `gpt_sovits.prompt_text`。
  改参考音频/文本后重启桌宠即可。
- 之前用的 `reference_013.wav`（013 片段）会让 GPT-SoVITS 在每段语音前复读参考文本末尾
  “做不到的人反而活得比较开心”；这是参考音频内容泄漏，换成 003 片段后多组文本/随机种子已不再复读。
  如果更喜欢 013 的语气，也可以把 `prompt_text` 留空（无参考文本模式，实测同样不复读，但参考语气会变弱）。
- 模型：GPT-SoVITS v2ProPlus（`s1v3.ckpt` + `v2Pro/s2Gv2ProPlus.pth`），配置在
  `.gpt_sovits/GPT-SoVITS-main/GPT_SoVITS/configs/tts_infer_pet.yaml`。
- 自动启动：桌面壳在 `data/config.json` 的 `gpt_sovits.enabled=true` 时启动 GPT-SoVITS，退出时一并结束。
  手动启动：
  ```powershell
  cd .gpt_sovits\GPT-SoVITS-main
  ..\venv\Scripts\python.exe api_v2.py -a 127.0.0.1 -p 9880 -c GPT_SoVITS\configs\tts_infer_pet.yaml
  ```
- 试听：用浏览器打开 [data/voice/gpt_sovits/samples/index.html](data/voice/gpt_sovits/samples/index.html)。
- 目前是零样本（参考音频）推理，**还没有用 12.7 分钟素材微调**。如果音色或稳定性还不够，
  可以继续用这 73 条做 GPT-SoVITS 微调。
- 采样参数用 v2ProPlus 默认值（`top_k=15`、`top_p=1.0`、`temperature=1.0`）；之前配置的 10 / 0.9 / 0.7 会让语音拖长 3~4 倍，已改回。
- 实测：GPT-SoVITS 服务冷启动约 30 秒；预热后短句 2~6 秒；最新桌宠冷启动自检 37.7 秒（更早环境繁忙时测过 130~144 秒）。
  搭建过程与依赖修正见 [docs/gpt-sovits-setup.md](docs/gpt-sovits-setup.md)。

## 重新编译 / 开发

```
backend/
  server.py       FastAPI 接口 + 静态页面托管（默认端口 18753）
  brain.py        DeepSeek 调用、提示词、情绪标签解析
  voice.py        GPT-SoVITS 调用
  store.py        配置、人设、SQLite 记忆
  lib/            后端 Python 依赖
  fetch_wiki_voices.py           从 BWiki 下载中配语音
  fetch_gpt_sovits_models.py / fetch_torch_curl.py  搭建 GPT-SoVITS 环境时的下载脚本
public/           网页版（app.js / pet.js / pet.css / Live2D 资源）
app/
  Pet.cs          C# WinForms + WebView2 桌宠壳（透明、置顶、拖拽、托盘、点击穿透、服务自启）
  build.ps1       编译脚本（系统自带 csc，输出 FeiyuePet.exe 并复制一份 绯月桌宠.exe）
data/             配置、人设、记忆、角色语音、GPT-SoVITS 素材
.gpt_sovits/      GPT-SoVITS 源码 + Python 3.12 虚拟环境 + 权重（约 11.6GB）
docs/             截图与搭建文档
```

- 重新编译：`powershell -ExecutionPolicy Bypass -File app\build.ps1`
  （脚本会下载 WebView2 SDK；也可用 `-Sdk <已解压的 SDK 目录>` 离线指定）。
- 只改网页/后端不需要重新编译 exe，重启桌宠即可。
- 直接启动后端调试：`python backend\server.py`。
- 自检：`FeiyuePet.exe --self-test`（报告在 `petdata\self-test.txt` 或 `%LOCALAPPDATA%\FeiyuePet\self-test.txt`）。

## 已验证 / 已知限制

已验证（本机）：Live2D 模型加载 48 个参数；透明窗口与桌面合成；点击区域上报与点击穿透；
自动启动并关闭后端与 GPT-SoVITS（退出后端口关闭）；无 Key 占位回复 → 气泡 → GPT-SoVITS（HTTP 200，32k WAV）
→ 前端播放 → 表情/口型链路；`--self-test` / `--shot` 自检；GPT-SoVITS 长句、带数字的 Markdown、带 emoji 的文本测试通过；
纯标点/纯 emoji 文本会安全返回无音频；最新冷启动自检 37.7 秒；参考片段已换成 003，并用 ASR 复核多组输出不再复读参考文本。

限制与后续可做：
- GPT-SoVITS 冷启动需要时间（最新自检约 38 秒，环境较差时可能 1~2 分钟）；之后约 2~6 秒。可以后续做文本/音频解耦、流式或预加载。
- 回复不是流式的：整段 LLM 完成后整句合成。
- 只支持文字输入，没有麦克风 ASR / 唤醒词。
- 还没有用 73 条语音做 GPT-SoVITS 微调（当前是零样本）。
- GPT-SoVITS 失败时没有替代语音（旧的 Edge TTS / RVC 已删除）。
- 点击穿透按「人物包围盒 + UI 区域」判定，不是逐像素级。
- 记忆只是最近 16 条原文，还没有摘要和长期向量记忆。
- 工具调用（提醒、开关程序、专注计时等）尚未接入。
- 角色形象 / 音色版权请仅用于个人用途。

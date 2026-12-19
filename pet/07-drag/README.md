# 阿蕾奇诺桌宠（Live2DPet）

把「绯月 Studio」里的阿蕾奇诺 Live2D 模型改造成了桌面桌宠。语音使用 **GPT-SoVITS 中配（黄莺）克隆**，
旧的 Edge TTS + RVC 方案已彻底移除。

- 透明、无边框、置顶的桌面窗口，左键拖动人物，滚轮缩放，透明区域点击穿透
- 文字聊天 + GPT-SoVITS 语音回复，播放时自动驱动口型
- 回复携带情绪标签，自动切换 Live2D 表情
- 输入栏可切换 DeepSeek、千问、豆包和本机 Ollama，齿轮里管理模型密钥、人设和开场白
- 对话记忆存在本机，可一键清空

![预览](docs/预览.png)

## 快速开始

1. 双击桌面上的 **阿蕾奇诺桌宠**。也可以在本目录运行 `阿蕾奇诺桌宠.exe`。英文名 `ArlecchinoPet.exe` 是同一程序，任选一个即可。桌面上的「绯月 Studio」仍用于模型预览和调试。
   启动时并行准备 WebView2 窗口和 Python 后端（127.0.0.1:18753）。再次打开中文名或英文名程序会唤回已有窗口。
2. 点输入框左侧的模型名切换。初次使用某个云平台时，在设置里填写对应平台的 **API Key**，点「保存并切换」。
3. 在输入框里打字，按 Enter 发送。

桌宠默认在人物显示后启动本机 GPT-SoVITS（127.0.0.1:9880），后台用“你好”静默预热一次。云端文字逐步显示，第一句准备好就开始合成。发送新消息会中断上条文字和语音，清空待播队列。只将已完整收到的对话写入记忆。

在齿轮设置的「语音预热」中选择模式。默认启动后预热，空闲 20 分钟释放显存。按需加载模式下，点击输入框或开始输入时才加载语音引擎，空闲 10 分钟释放显存。切换到按需模式后，已加载的引擎会按新的空闲期限退出。外部启动的服务由外部管理。首次运行和回收后重新加载仍可能需要几十秒，期间可以打字。等待语音端口开放的时限为 150 秒。

需要：64 位 Windows 10/11、Microsoft Edge WebView2 运行时、本机 Python（`pythonw.exe` 在 PATH）、
支持 CUDA 11.8 的 NVIDIA 驱动。后端依赖在 `backend/lib`；GPT-SoVITS 环境在 `.gpt_sovits`（约 11.6GB）。
窗口位置和 WebView2 数据默认保存在 `%LOCALAPPDATA%\FeiyuePet`。可用 `FEIYUE_PET_HOME` 指定可写目录。默认目录不可写时，窗口会回退到程序旁的 `petdata\`。密钥位置独立于窗口目录。

不想用桌面窗口也可以双击 `启动网页版.cmd`，用浏览器打开 `http://127.0.0.1:18753/?pet=1`。

## 操作

| 操作 | 说明 |
|---|---|
| 左键拖动人物 | 移动桌宠窗口，位置会记住 |
| 滚轮 | 缩放人物 |
| 底部输入框 | 打字聊天；Enter 发送 |
| 模型名 | 选择平台和模型，从下一条消息生效 |
| 齿轮按钮 | 配置模型、密钥、对话范围、语音预热，展开「人设与开场白」可编辑角色 |
| 右键人物或托盘图标 | 和阿蕾奇诺说话、打开设置、窗口置顶、整窗点击穿透、隐藏到托盘、退出 |
| 点击穿透 | 鼠标在人物和聊天栏上可点击；移到透明区域自动穿透，也可在托盘菜单手动整窗穿透 |
| 托盘图标双击 | 显示 / 隐藏桌宠 |

设置里不再有 TTS 引擎、TTS 音色、语速/RVC 等选项：GPT-SoVITS 已经是唯一的语音方案。

## 切换模型

0.1.5 保留原有 DeepSeek 设置。选好的模型会在下次启动时恢复。切换不触发对话请求，正在生成的回复仍由原来的模型完成。请求失败时不会自动转发给其他平台。

| 平台 | 可选模型 | 准备工作 |
|---|---|---|
| [DeepSeek](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) | Flash、V4 Pro、旧配置 Chat | 沿用原密钥。若旧模型不可用可选 Flash |
| [千问](https://help.aliyun.com/zh/model-studio/role-play) | Plus Character、Flash Character、Plus | 填阿里云百炼北京地域密钥。使用[专属域名](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope)时另填业务空间 ID |
| [豆包](https://console.volcengine.com/ark/region%3Acn-beijing/docs/model-list) | Seed Character 260628、251128 | 填火山方舟北京地域密钥。也可选「自定义模型 ID」输入已开通的接入点 ID |
| [Ollama](https://docs.ollama.com/quickstart) | qwen3.5:4b 或本机已安装的其他模型 | 需自行准备正在运行的本机服务和模型。仅连接 127.0.0.1:11434，桌宠不下载模型 |

选择平台时会清空尚未保存的密钥输入。模型下拉框里的「自定义模型 ID」可保存一个常用自定义名称。该栏只填模型或接入点 ID，不能填写网址。云平台的余额、模型权限及可用性以各自控制台为准。

默认同平台的模型共用对话，各平台之间分开。若希望某个平台获得其他平台的上下文，选中该平台，打开「允许此平台使用其他平台的近期对话」并保存。此时向该平台发消息会一并提供各平台最近的对话，默认共 16 条。关闭后会恢复单平台范围。人设、音色、表情和桌宠外观始终共用。「清空全部记忆」会删除本机当前角色在各平台的对话记录。

## 语音链路

```
文字 → 当前模型流式回复（人设和选定范围的对话）
     → /api/chat/stream 解析表情、更新台词、按标点提交语音片段
     → /api/tts/stream 调用 GPT-SoVITS（v2ProPlus，分段模式 1）
     → 解析 WAV 头与 PCM 数据，Web Audio 顺序播放，AnalyserNode 驱动 ParamMouthOpenY
```

- 情绪标签可选值：`neutral / happy / sad / angry / surprised / focused / soft_smile / wink`，
  映射在 `data/characters/feiyue/character.json` 的 `emotions` 字段。
- GPT-SoVITS 不可用时：回复文字仍会显示，但没有语音；原因写在 `data/backend.log`。
- 送到 GPT-SoVITS 前的文本会清掉 emoji、Markdown 记号和 TTS 不支持的符号；纯符号/emoji 回复只显示文字、不配音。
- 未配置密钥的云平台会提示先填写密钥。
- 保留原有 /api/chat 和 /api/tts 接口。分段流首次出声前失败时，前端会尝试一次普通 WAV 播放。收到部分音频后中断不会从头重播。
- 在 data/backend.log 中查看 Chat first phrase、Voice first PCM 和 Chat complete，分别记录首句就绪、每段本机合成收到首批采样、全文完成的耗时。首批采样耗时不含等待大模型或音频设备的时间。

## 人设与配置

0.1.3 版使用「阿蕾奇诺」作为角色名，代号「仆人」。默认关系是曾经合作、彼此信任的老朋友。设置中的「人设」和「开场白」可以分别编辑。程序保留旧的内部编号 `feiyue`、配置目录和加密密钥位置，以便继续使用原有记忆与设置。

| 位置 | 内容 |
|---|---|
| `data/characters/feiyue/character.json` | 名字、开场白、system prompt、情绪→表情映射、temperature、记忆条数 |
| `data/config.json` | 当前平台、各平台模型、对话范围、语音参考音频和采样参数 |
| `%LOCALAPPDATA%\FeiyuePet\secrets\` | Windows 当前用户加密保存的 deepseek.dpapi、qwen.dpapi 和 doubao.dpapi |
| `data/memory/chat.sqlite3` | 对话记忆（首次聊天时创建） |
| `data/backend.log` | 后端日志 |

密钥留空会保留原密钥。DeepSeek、千问、豆包分别优先使用环境变量 `DEEPSEEK_API_KEY`、`DASHSCOPE_API_KEY`、`ARK_API_KEY`。更换电脑或 Windows 账户时，请重新填写密钥。

在线聊天会把人设、选定范围的对话和本次输入发给所选平台。分享项目文件时请排除 `data/memory`、日志和整个 `secrets` 目录。

## GPT-SoVITS 音色

- 中配（黄莺）语音来自 BWiki「阿蕾奇诺语音」页面：已下载 73 条（约 12.7 分钟）到
  `data/voice/gpt_sovits/raw_zh/`，并保存逐条文本。仅用于个人桌宠，请勿分发。
- 参考音频：`data/voice/gpt_sovits/reference_003.wav`（3.8 秒，取自「闲聊·家庭」），
  参考文本“孩子们在做什么？算了，由他们去吧。”同步在 `data/config.json` 的 `gpt_sovits.prompt_text`。
  改参考音频/文本后重启桌宠即可。
- 之前用的 `reference_013.wav`（013 片段）会让 GPT-SoVITS 在每段语音前复读参考文本末尾
  “做不到的人反而活得比较开心”；这是参考音频内容泄漏，换成 003 片段后多组文本/随机种子已不再复读。
  如果更喜欢 013 的语气，也可以把 `prompt_text` 留空（无参考文本模式，实测同样不复读，但参考语气会变弱）。
- 当前使用 GPT 预训练权重 `s1v3.ckpt` 和第 8 轮 SoVITS 微调权重 `SoVITS_weights_v2ProPlus/feiyue_ft_e8_s304.pth`，配置在
  `.gpt_sovits/GPT-SoVITS-main/GPT_SoVITS/configs/tts_infer_pet.yaml`。
- `data/config.json` 中的 `gpt_sovits.enabled` 控制语音开关。桌面版和网页版共用按需启动逻辑。同一语音进程会复用主参考音频的说话人特征。更新 GPT-SoVITS 后请复查 `TTS_infer_pack/TTS.py` 的缓存逻辑。
- 已手动启动的服务会被复用，其显存由该服务自行管理。如果需要手动常驻，可在项目目录运行以下命令。
  ```powershell
  cd .gpt_sovits\GPT-SoVITS-main
  ..\venv\Scripts\python.exe api_v2.py -a 127.0.0.1 -p 9880 -c GPT_SoVITS\configs\tts_infer_pet.yaml
  ```
- 试听：用浏览器打开 [data/voice/gpt_sovits/samples/index.html](data/voice/gpt_sovits/samples/index.html)。
- 本机已修复中文分段时重复加入后半句的问题。更新 GPT-SoVITS 源码后，请复查 `TTS_infer_pack/TextPreprocessor.py` 中的中文分段逻辑。
- 采样参数用 v2ProPlus 默认值（`top_k=15`、`top_p=1.0`、`temperature=1.0`）；之前配置的 10 / 0.9 / 0.7 会让语音拖长 3~4 倍，已改回。
- 搭建过程与依赖修正见 [语音配置说明](docs/gpt-sovits-setup.md)。

## 重新编译 / 开发

```
backend/
  server.py       FastAPI 接口 + 静态页面托管（默认端口 18753）
  providers.py    模型列表、平台地址和对话范围
  brain.py        多平台请求、流式回复、提示词和情绪标签解析
  voice.py        GPT-SoVITS 调用
  http_clients.py 云端及本地独立的 HTTP 连接池
  voice_runtime.py  本机语音按需启动、合成期间的保护与空闲回收
  store.py        配置、人设、SQLite 记忆
  key_store.py    Windows 当前用户加密、旧密钥迁移
  lib/            后端 Python 依赖
  fetch_wiki_voices.py           从 BWiki 下载中配语音
  fetch_gpt_sovits_models.py / fetch_torch_curl.py  搭建 GPT-SoVITS 环境时的下载脚本
public/           网页版（app.js / pet.js / speech.js / pet.css / Live2D 资源）
app/
  Pet.cs          C# WinForms + WebView2 桌宠壳（透明、置顶、拖拽、托盘、点击穿透、服务自启）
  build.ps1       编译脚本（系统自带 csc，输出 ArlecchinoPet.exe 并复制一份 阿蕾奇诺桌宠.exe）
data/             配置、人设、记忆、角色语音、GPT-SoVITS 素材
.gpt_sovits/      GPT-SoVITS 源码 + Python 3.12 虚拟环境 + 权重（约 11.6GB）
docs/             截图与搭建文档
```

- 重新编译：`powershell -ExecutionPolicy Bypass -File app\build.ps1`
  （脚本会下载 WebView2 SDK；也可用 `-Sdk <已解压的 SDK 目录>` 离线指定）。
- 只改网页/后端不需要重新编译 exe，重启桌宠即可。
- 直接启动后端调试：`python backend\server.py`。
- 离线自检可在本目录的 PowerShell 中运行 `.\阿蕾奇诺桌宠.exe --self-test`。它检查模型、窗口交互和本地语音接口，不提交聊天记录，不播放声音。报告写入窗口数据目录的 `self-test.txt`。

## 已验证 / 已知限制

0.1.3 版已验证角色配置、开场白、设置界面和八种表情标签，并通过离线语音回归测试。0.1.2 版已在本机验证模型加载、合成期间保持进程、空闲回收和再次预热。无界面浏览器中已验证文字先显示、表情切换、静音口型同步和播放结束清理。桌面窗口的实际启动时长和扬声器播放需要在 Windows 桌面环境中另测。

可在项目目录运行 `python -B -m unittest discover -s tests -v` 做离线回归检查。它不访问真实对话、在线模型或显卡。

0.1.4 的可选实机检查使用独立端口和固定测试句，不调用在线模型。运行 `python -B tests/benchmark_voice.py` 比较预热后的整段和分段合成时间。运行 `python -B tests/browser_fixture.py` 检查静音播放、口型、打断及设置，需要 Node.js 能找到 Playwright，并安装 Edge。这两项都临时加载本机语音模型，测试结束后退出。

限制与后续可做：
- GPT-SoVITS 冷启动需要时间，首次语音回复可能较慢。
- 断句以自然停顿为主。短句或没有标点的回复可能等到全文返回才开始合成。
- 只支持文字输入，没有麦克风 ASR / 唤醒词。
- GPT-SoVITS 失败时没有替代语音（旧的 Edge TTS / RVC 已删除）。
- 点击穿透按「人物包围盒 + UI 区域」判定，不是逐像素级。
- 记忆只是最近 16 条原文，还没有摘要和长期向量记忆。
- 工具调用（提醒、开关程序、专注计时等）尚未接入。
- 角色形象 / 音色版权请仅用于个人用途。

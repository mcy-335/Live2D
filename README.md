# Live2DPet · 阿蕾奇诺与队长

Windows 桌宠 0.1.7。支持阿蕾奇诺与披风版队长，内置两套可切换的 Live2D 模型、独立人设、对话记忆和当地时间感知。

![阿蕾奇诺与队长的模型高度对照](docs/角色对比.png)

[队长精修版与角色接入](docs/角色切换与素材接入.md) · [可选语音配置](docs/gpt-sovits-setup.md) · [旧版归档分支](https://github.com/mcy-335/Live2D/tree/archive/pre-live2dpet)

## 快速开始

1. 在 64 位 Windows 10 或 11 上准备 Python 3.12 和 Microsoft Edge WebView2 运行时。确保能通过 PATH 找到 `python.exe` 和 `pythonw.exe`。
2. 下载并解压 [main 分支 ZIP](https://github.com/mcy-335/Live2D/archive/refs/heads/main.zip)，或克隆仓库。保留目录结构，先运行 `安装依赖.cmd` 安装后端依赖。
3. 双击 `阿蕾奇诺桌宠.exe`。英文名 `ArlecchinoPet.exe` 是同一程序。也可以运行 `启动网页版.cmd`，在浏览器中打开 `http://127.0.0.1:18753/?pet=1`。
4. 打开齿轮设置，选择对话平台和模型。云端平台需要填写自己的 API Key，使用 Ollama 时请先在电脑上准备好本地服务与模型。
5. 在「桌宠角色」选择「队长 · 卡皮塔诺」，点「切换角色」即可使用精修版队长。程序会记住上一次选择，切换前请先保存人设等修改。

**公开版默认关闭语音。** 两位角色的模型、表情和文字对话可以独立使用，无需安装 GPT-SoVITS。仓库保留语音接口和训练脚本，音频、训练数据和音色权重由使用者在本机准备。

窗口状态保存在 `%LOCALAPPDATA%\FeiyuePet`，可用 `FEIYUE_PET_HOME` 更换目录。默认目录不可写时窗口数据回退至 `petdata/`。密钥位置独立于窗口目录。

## 操作

| 操作 | 说明 |
|---|---|
| 左键按住人物拖动 | 桌面版移动窗口，松手保存位置。网页版在画布内移动人物 |
| 滚轮 | 缩放人物 |
| 底部输入框 | 打字聊天；Enter 发送 |
| 模型名 | 选择平台和模型，从下一条消息生效 |
| 齿轮按钮 | 切换角色，配置模型、密钥、对话范围、语音预热，展开「人设与开场白」可编辑当前角色 |
| 右键人物或托盘图标 | 和当前角色说话、打开设置、窗口置顶、整窗点击穿透、隐藏到托盘、退出 |
| 点击穿透 | 鼠标在人物和聊天栏上可点击；移到透明区域自动穿透，也可在托盘菜单手动整窗穿透 |
| 托盘图标双击 | 显示 / 隐藏桌宠 |

从 0.1.6 开始，齿轮会先打开设置面板，再刷新本机配置。如果误开了「整窗点击穿透」，右键任务栏托盘里的桌宠图标，选择「打开设置」即可恢复鼠标操作。更新后请先从托盘退出旧版，再从原来的快捷方式启动。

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

同一角色默认在同平台的各个模型之间共用对话。若希望某个平台获得其他平台的上下文，选中该平台，打开「允许此平台使用其他平台的近期对话」并保存。此时向该平台发消息会一并提供当前角色在各平台最近的对话，默认共 16 条。关闭后会恢复单平台范围。「清空当前角色记忆」只删除本机当前角色在各平台的对话记录。

## 当地时间与聊天间隔

每次发消息时，桌宠都会读取 Windows 的当地日期、星期、时间和时区偏移。每个角色按上面的记忆范围，从最近一次保存的对话算起，关机期间也算在内。比如昨晚 23:58 聊完，今天 00:03 再问，角色能知道上次聊天是昨天，实际只过了 5 分钟。

时间信息会随对话提供给当前选择的模型，包括云端模型。桌宠不需要定位权限。当地时间以电脑设置为准，出行后请确认 Windows 时区已更新。清空记忆后，角色仍能知道现在几点，但没有上次聊天时间可供比较。开场白仍使用设置里填写的文本。

## 本机语音

按[本机语音接入说明](docs/gpt-sovits-setup.md)配置音频、权重和 GPT-SoVITS 引擎。两位角色可以分别开启语音。启用后支持分段合成、情绪动作、说话时的口型或颔首，以及发送新消息打断上一条回复。

## 人设与配置

程序使用「阿蕾奇诺」作为角色名，代号「仆人」。默认关系是曾经合作、彼此信任的老朋友。设置中的「人设」和「开场白」可以分别编辑。程序保留旧的内部编号 `feiyue`、配置目录和加密密钥位置，以便继续使用原有记忆与设置。

阿蕾奇诺的人设文件默认开启 `restrained_speech`。切换模型后，气泡和语音仍会省去常见的句首垫话和句尾拖音，保留引号内的台词。程序仅在构建上下文时清理之前的角色台词，原有聊天记录和用户消息不变。将该字段改为 `false` 可以关闭这一步过滤，人设提示词仍然生效。

| 位置 | 内容 |
|---|---|
| `data/characters/feiyue/character.json` | 名字、开场白、system prompt、情绪→表情映射、temperature、记忆条数 |
| `data/characters/capitano/` | 队长的人设、模型与独立语音配置 |
| `data/voice/capitano/` | 本地自备的队长音色权重与参考音频 |
| `data/config.json` | 当前平台、各平台模型、对话范围、语音参考音频和采样参数 |
| `%LOCALAPPDATA%\FeiyuePet\secrets\` | Windows 当前用户加密保存的 deepseek.dpapi、qwen.dpapi 和 doubao.dpapi |
| `data/memory/chat.sqlite3` | 对话记忆（首次聊天时创建） |
| `data/backend.log` | 后端日志 |

密钥留空会保留原密钥。DeepSeek、千问、豆包分别优先使用环境变量 `DEEPSEEK_API_KEY`、`DASHSCOPE_API_KEY`、`ARK_API_KEY`。更换电脑或 Windows 账户时，请重新填写密钥。

在线聊天会把人设、选定范围的对话、时间信息和本次输入发给所选平台。请勿提交个人设置、密钥、日志、聊天记录或语音素材。编辑人设后记得检查 `data/characters/` 下的本地改动。

## 开发和测试

在仓库根目录使用 PowerShell。修改后端或页面后，退出托盘程序再启动即可。

```powershell
python -m pip install -r backend/requirements.txt --target backend/lib
python -B -m unittest discover -s tests -v
python backend/server.py
```

重新编译桌面程序可运行 `powershell -ExecutionPolicy Bypass -File app\build.ps1`。脚本会下载 WebView2 SDK，也支持用 `-Sdk` 指向已解压的本地 SDK。

| 目录 | 内容 |
|---|---|
| `app/` | C# WinForms 桌面窗口与 WebView2 宿主 |
| `backend/` | FastAPI、模型请求、时间感知、对话记忆、密钥和语音进程管理 |
| `public/` | 桌宠页面、Live2D 运行时、角色模型与动作 |
| `data/characters/` | 角色人设和模型、音色配置 |
| `tests/` | 离线回归测试和可选实机测试 |
| `tools/capitano/` | 原项目的语音处理与训练脚本，依赖本地数据集 |

## 版本与素材

历史建模工程、绯月 Studio 旧版和桌宠旧版备份已保留在 [archive/pre-live2dpet](https://github.com/mcy-335/Live2D/tree/archive/pre-live2dpet)，也可按[原有标签](https://github.com/mcy-335/Live2D/tags)查阅各阶段版本。

本项目为个人学习用途的同人桌宠。角色与原作相关素材归各自权利人所有。第三方运行库的许可信息见 [public/vendor](public/vendor/) 和相应文件头。

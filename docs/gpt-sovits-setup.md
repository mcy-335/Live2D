# 可选的 GPT-SoVITS 本机语音

公开版默认使用文字聊天。两位角色可以单独启用语音。仓库不含参考音频、原始录音、试听文件、语音模型权重或训练环境。请使用自己有权使用的音频和权重。

## 1. 准备推理服务

桌宠使用 [GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS) 的 `api_v2.py` 和 v2ProPlus 配置。按该项目的说明安装依赖并准备相应预训练模型。由桌宠管理本地语音进程时，目录应为

```text
.gpt_sovits/
  venv/Scripts/python.exe
  GPT-SoVITS-main/
    api_v2.py
    GPT_SoVITS/configs/tts_infer_pet.yaml
    GPT_SoVITS/pretrained_models/
```

复制引擎自带的推理配置为 `tts_infer_pet.yaml`。在 `custom` 下设置 `version`、`device`、`is_half`、`bert_base_path`、`cnhuhbert_base_path`、`t2s_weights_path` 和 `vits_weights_path`。这些模型路径相对于 `GPT-SoVITS-main`，默认音色使用此处的权重。先在本机准备好所需依赖和模型缓存，程序启动语音进程时启用离线模式。

## 2. 为阿蕾奇诺配置语音

退出桌宠，在 `data/config.json` 中合并下列配置。文件已存在时请保留原有平台等设置。将 `prompt_text` 换成参考音频实际说出的内容。

```json
{
  "gpt_sovits": {
    "enabled": true,
    "warm_mode": "on_demand",
    "endpoint": "http://127.0.0.1:9880",
    "ref_audio": "data/voice/gpt_sovits/reference_003.wav",
    "prompt_text": "这里填写参考音频的准确转写。",
    "prompt_lang": "zh",
    "text_lang": "zh"
  }
}
```

## 3. 为队长配置独立音色

1. 把参考音频和兼容的 SoVITS 权重分别放到 `data/voice/capitano/reference.wav` 与 `data/voice/capitano/voice.pth`。
2. 编辑 [profile.json](../data/characters/capitano/profile.json) 中的 `voice`，更新 `prompt_text`，再将 `enabled` 设为 `true`。可以指定 `gpt_weights_path`，留空时共用默认 GPT 权重。此处各路径相对于仓库根目录。
3. 重启桌宠并切换角色。若配置要求的文件缺失，该角色会从列表中隐藏。可先恢复 `enabled` 为 `false` 使用文字模式。

## 4. 验证与排查

开启语音后发送一句短消息。首次合成需要加载模型，期间可以继续打字。按需加载模式空闲 10 分钟回收语音进程，启动预热模式空闲 20 分钟回收。外部已启动的同端口服务由外部管理，使用独立权重时请先退出外部服务。

遇到问题时请检查推理环境、权重兼容性、转写和端口。进程管理见 [voice_runtime.py](../backend/voice_runtime.py)，分句和合成请求见 [voice.py](../backend/voice.py)。`tools/capitano/` 下的训练脚本依赖原始语料及标注，普通聊天和推理无需执行。

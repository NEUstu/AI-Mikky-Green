# ai明前奶绿（AI Mikky Green）语音一键生成

**奶绿花间电台**是 Windows 本地语音与视频工具。可以把文稿配成带字幕的旁白，给自己的录音或演唱换声，也能把配音做成口播视频。

**拿到已配置的本地目录**，保留整个目录，双击 `奶绿花间电台.exe`。先在「文字配音」输入一小段话，选择「自动混读」和「清澈降噪」，点击「生成配音」后试听。点击「作品目录」可找到生成的文件。需要剪辑时，把同名 WAV 和 SRT 一起导入剪辑软件。

**从 GitHub 获取源码**，请先按下方说明准备运行环境和有权使用的音色包。源码不附带训练录音、个人文稿、专用模型权重或完整 MamboTTS。编译生成的 EXE 负责启动本地环境，单独复制 EXE 无法运行。项目不需要 Fish Audio 账号，亦不调用其语音接口。

![花间电台主界面](studio.png)

生成后如果看到「定位疑点」，点击即可跳到疑似读错的句子。多次点击会依次播放各处疑点。选择文字后可以单独标记语言。若只想制作带歌词的翻唱视频，在「歌曲翻唱」选择本地原唱，保留人声分离，导出选「雨景歌词」。要配动态海岸画面则选「海岸手记」。

## 五个页面怎么选

| 页面 | 适合的输入 | 结果与注意事项 |
| --- | --- | --- |
| 文字配音 | 中文、英语、日语或混合长稿 | 48 kHz 单声道 WAV 和逐段 SRT。默认会自动回听可疑段落 |
| 录音换声 | 自己录制的干净独白 | WAV。保留说话时间线，适合把停顿和重音直接演出来 |
| 歌曲翻唱 | 已获授权、含主唱的音频，或自己录的清唱 | WAV。混音版开启人声分离，清唱关闭分离。纯伴奏缺少可跟随的人声 |
| 影视配音 | 有权改编、带对白的本地视频 | MP4。替换首条音轨中的人声，尽量保留背景和画面。多人对白会一起转换 |
| 视频创作 | 配音或歌曲音频，可配同名字幕与封面 | 口播、封面歌词视频或原创动态 MV。换声与视频制作也可串联 |

主持人使用原创 2D 立绘，嘴部开合由音量驱动。没有绑定 Live2D 骨骼或逐音素口型。影视换声保持原画面，不会重绘演员嘴型、翻译台词或自动区分角色。

## 长稿和中英日混读

长稿可用「导入 TXT」读取。一般用逗号和句号就够了。先听一遍自动判断的版本，遇到纯汉字日语地名、短英文或紧贴的多语种词组，选中词组后点「指定语言」。也可直接把标记放在词组开头，后续沿用该设置，可用 `[auto]` 恢复自动判断。

```text
欢迎回到花间电台。今天的留言来自[ja]東京都渋谷区[zh]的一位听众。
[en]Thank you for your message![短停][ja]また明日ね。[长停][auto]我们明天见。
```

- `[zh]`、`[en]`、`[ja]` 分别指定中文、英语和日语。`[短停]` 目标约 0.24 秒，`[长停]` 目标约 0.60 秒，也可写 `[break]`、`[long-break]`。连续插入会累加。标记不读出。
- 已移除 180 字和停顿标记个数限制。长文按短句合成，逐段写盘。中断后用同一文稿、参考音色、语速、种子、语言、音质和回听设置重试，可继续已完成的段落。更换模型文件后请勿沿用旧断点。
- 一小时旁白的 WAV 约 346 MB，导出时还有一份临时音频，请预留磁盘空间。接近 4 GiB 时切换到 RF64，部分播放器需要先分章导出。字幕按实际语段计时，剪辑前请检查人名、数字和跨语言停顿。
- 做口播时先生成 `旁白.wav` 和 `旁白.srt`，可先校对字幕，再在「视频创作」中选择旁白音频和「花间口播」。字幕需要与音频同目录、同名。

## 从源码配置

需要 Windows、可用的 NVIDIA CUDA 显卡及驱动、兼容的 MamboTTS 便携环境和 .NET Framework C# 编译器。语音推理会检查 CUDA。下面的目录名以代码读取的位置为准。

```text
MamboTTS/
  runtime/pythonw.exe                 桌面界面，需 PySide6
  GPT-SoVITS/
    runtime/python.exe                语音和视频工作进程
    runtime/ffmpeg.exe
    GPT_SoVITS/pretrained_models/
      chinese-hubert-base/
      chinese-roberta-wwm-ext-large/
      s1v3.ckpt
      gsv-v4-pretrained/s2Gv4.pth
      gsv-v4-pretrained/vocoder.pth
      gsv-v5-pretrained/vocoder.pth
    tools/asr/models/
      speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-pytorch/
      punc_ct-transformer_zh-cn-common-vocab272727-pytorch/
    tools/uvr5/uvr5_weights/model_bs_roformer_ep_317_sdr_12.9755.ckpt
```

保留整合包自带的 GPT-SoVITS 源码、语言词典和 Python 依赖。工作进程使用支持 CUDA 的 PyTorch、NumPy、SciPy、SoundFile、FunASR、OpenAI Whisper、pyopenjtalk、pypinyin、jieba_fast、OpenCV 和 Pillow 等。BS-RoFormer 权重用于人声分离。纯人声可关闭分离。

在 `voice.py` 旁准备 `models/`。以下是本地配置使用的文件名，可根据自己有权使用的 v4 权重修改 `voice.json`。

| 文件 | 用途 |
| --- | --- |
| `voice.json` | `gpt`、`sovits` 为相对 `models/` 的权重路径，`styles` 保存四种风格的提示音和采样参数 |
| `Laplace-e6.ckpt`、`Laplace_e2_s152_l32.pth` | 中文语义模型和 SoVITS v4 音色权重 |
| `refer.wav`、`warm.wav`、`talk.wav`、`bright.wav`、`calm.wav`、`ask.wav` | 每段配一个同名 UTF-8 `.txt`，内容与中文参考录音逐字相符。推荐 3 至 10 秒干净独白 |
| `rhythm.json` | `chat`、`questions` 两组节奏统计。各有 `pace`、`span`、`longest`、`pitch` 的第 10、50、90 百分位，生成逻辑见 `rhythm.py` |
| `whisper-base.pt` | 英日回听及媒体内容识别使用的本地 Whisper 权重 |

在项目根目录打开 PowerShell，把示例路径换成实际安装位置。`MAMBO_HOME` 指向同时包含 `runtime` 和 `GPT-SoVITS` 的那一级。需要以后直接双击时，可将它设为 Windows 用户环境变量，再重新打开文件夹。

```powershell
$env:MAMBO_HOME = 'C:\Apps\MamboTTS'
.\build.ps1
& '.\奶绿花间电台.exe' --mambo-home $env:MAMBO_HOME
```

`build.ps1` 使用系统 .NET Framework 的 `csc.exe` 编译 `Launcher.cs`，缺少图标时自动生成。编译前关闭已打开的同名程序。构建不会下载模型或训练音色。

## 命令行

在同一个 PowerShell 窗口运行。使用整合包内层的 Python，以便程序定位预训练模型和 FFmpeg。把示例中的输入文件换成自己已获授权的本地素材，输出文件名必须是新的。

```powershell
$py = Join-Path $env:MAMBO_HOME 'GPT-SoVITS\runtime\python.exe'
& $py -B .\voice.py --help
& $py -B .\voice.py --text '晚上好！[en]Welcome back.[ja]おかえり。' --out .\问候.wav
& $py -B .\voice.py --text-file .\文稿.txt --lang auto --style steady --speed 1.0 --quality clear --seed 2026 --out .\旁白.wav
& $py -B .\voice.py --media .\旁白.wav --mode talk --title '晚间来信' --out .\口播.mp4
```

- `--text-file` 读取 UTF-8 文稿，适合长文，也能避开系统命令行长度限制。`--lang` 可选 `auto / zh / en / ja`。`--style` 可选 `chat / steady / lively / calm`。`--speed` 的范围为 0.70 至 1.40。
- `--quality clear` 为默认清晰档，`--quality original` 用于对照。`--fast` 让文字配音只生成一次，跳过回听重试。正式导出建议保留回听。命令行出现 `REVIEW` 时，按列出的段号对照 SRT 试听。
- `--audio` 用于 1 至 30 秒的短 WAV，可用 `--transcript` 提供录音原文。长录音使用 `--media` 搭配 `--mode record`。一次只选 `--text`、`--text-file`、`--audio`、`--media` 中的一种。

```powershell
& $py -B .\voice.py --audio .\短录音.wav --transcript '今天我们去看花。' --out .\短录音换声.wav
& $py -B .\voice.py --media .\访谈.wav --mode record --no-stems --out .\访谈换声.wav
& $py -B .\voice.py --media .\自录清唱.wav --mode song --no-stems --out .\清唱换声.wav
& $py -B .\voice.py --media .\授权混音.flac --mode song --stems --out .\翻唱.wav
& $py -B .\voice.py --media .\授权短片.mp4 --mode film --stems --out .\短片配音.mp4
```

`--stems` 分离主唱或对白并混回背景，`--no-stems` 将整条音轨当作人声处理。后者只适合干声。`song`、`film`、`songcover`、`songmv` 默认开启分离，`record` 默认关闭。

| 视频模式 | 输入与输出 |
| --- | --- |
| `talk` | 「花间口播」用现有配音生成口播 MP4，读取同名 SRT |
| `cover` | 「雨景歌词」用现有音频生成封面歌词 MP4，保留输入音色 |
| `songcover` | 先翻唱，再用原始输入旁的封面和歌词制作 MP4，另存同名翻唱 WAV |
| `mv` | 「海岸手记」用现有音频驱动原创动态场景，导出 MP4 |
| `songmv` | 先翻唱，再渲染动态 MV，另存同名翻唱 WAV |

```powershell
& $py -B .\voice.py --media .\授权混音.flac --mode cover --title '春日手记' --out .\封面版.mp4
& $py -B .\voice.py --media .\授权混音.flac --mode songcover --title '春日手记' --out .\换声封面版.mp4
& $py -B .\voice.py --media .\翻唱.wav --mode mv --title '春日手记' --out .\动态版.mp4
& $py -B .\voice.py --media .\授权混音.flac --mode songmv --title '春日手记' --out .\换声动态版.mp4
```

为 `授权混音.flac` 放置同目录的 `授权混音.png` 或 `授权混音.jpg` 和 `授权混音.lrc` 或 `授权混音.srt`。封面模式优先读取带时间戳的 LRC。没有歌词时仍可制作视频。若已生成翻唱 WAV，后续更换画面可直接用 `cover` 或 `mv`，避免二次换声。

## 使用边界与排查

- 翻唱依赖输入演唱的音高和时值。多人和声、长拖腔、过量混响、伴奏泄漏都可能导致失真。请先用一小段单人干声试听。影视输出只选第一路有效画面和首条音轨，其他音轨和字幕需要另行保留。
- 若仍有沙沙声，先用相同短稿、风格和种子对照两个音质档。再用纯人声关闭分离，与混音开启分离的版本对照。详细原理、试验数值和排查顺序见[技术记录](技术记录.md)。
- 缺显存时关闭其他占用 GPU 的程序后重试。缺少模型时核对上面的两棵目录及所选 Python。公开分享前排除 `models/` 中的权重与录音、`work/`、日志和输出目录，断点文件也可能包含可还原的声音。
- 请只导入有权使用的声音、歌曲、歌词、画面与视频，发布时标明 AI 合成并遵守素材授权范围。

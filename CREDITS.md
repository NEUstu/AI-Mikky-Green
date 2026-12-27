# 感谢与来源

感谢明前奶绿的创作，感谢 LAPLACE 站点维护者、画师和参与整理资料的社区成员。也感谢创建并维护本地语音工具、模型与多媒体库的所有开发者。

本仓库是非官方爱好者项目。项目名称仅用于说明音色与角色主题。请勿以本人、官方团队或站点名义发布生成物。使用者应按各素材与模型的授权范围使用和分发，并清晰注明 AI 生成。

## 角色与画面

- 默认立绘由项目提供方提交。口型预览基于该图，`figurine.py` 根据图中的贝雷帽、眼镜、针织衫、挂绳等特征建模。三维形象是本项目制作的半身像，服装配色为扩展设计。
- 主题选择参考 [LAPLACE 设置](https://laplace.live/settings) 和 [站点介绍](https://laplace.live/about)。本包采用下面列出的六张静态贴纸作为主题图标和边角装饰。没有将其他角色的示例骨骼模型当作明前奶绿原版模型。
- 麦克风和本地 WAV 播放使用音量驱动。外部模型预览支持自备的 Cubism 文件，请按 [Live2D](https://www.live2d.com/) 及各模型的说明使用。
- 内置试听音频及提示片段由本地合成产生。演示只使用语音，未附带商业音乐、原版 MV、歌词或第三方影视视频。

| 主题 | 站点原图 |
| --- | --- |
| 出道服 v1.0 | [debut.png](https://rsrc.laplace.cn/assets/stickers/original-suit-no-text/8.png) |
| 出道服 v1.1 | [debut11.png](https://rsrc.laplace.cn/assets/stickers/original-suit-no-text/15.png) |
| 夜的亡灵 | [nocturne.png](https://rsrc.laplace.cn/assets/stickers/uotn/30.png) |
| 白日战斗服 | [daylight.png](https://rsrc.laplace.cn/assets/stickers/white-battle-suit-flower-no-text/21.png) |
| 奶小绿 | [chibi.png](https://rsrc.laplace.cn/assets/stickers/white-battle-suit-v2/5.png) |
| 春秋常服 | [autumn.png](https://rsrc.laplace.cn/assets/stickers/spring-fall-suit-no-text/19.png) |

## 软件与模型

| 贡献方 | 本项目中的用途 |
| --- | --- |
| MamboTTS，Tsukimisaka | 便携推理环境与模型适配。发行包保留原版说明与 MIT 文本 |
| [RVC-Boss / GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS) | 多语种语义建模、HuBERT 音频编码、SoVITS 解码与声码器。发行包保留上游 LICENSE |
| [PyTorch](https://pytorch.org/)、[Transformers](https://github.com/huggingface/transformers)、[ONNX Runtime](https://onnxruntime.ai/) | 模型推理及加速 |
| [FunASR](https://github.com/modelscope/FunASR)、[OpenAI Whisper](https://github.com/openai/whisper) | 中文与多语种回听、标点和校读 |
| [g2pW](https://github.com/GitYCC/g2pW)、[pyopenjtalk](https://github.com/r9y9/pyopenjtalk) | 中文多音字及日语读音 |
| [BS-RoFormer](https://github.com/lucidrains/BS-RoFormer)、GPT-SoVITS 的 UVR 工具 | 分离人声与背景 |
| [FFmpeg](https://ffmpeg.org/)、[OpenCV](https://opencv.org/)、[Pillow](https://python-pillow.org/) | 音视频解码、滤镜、画面绘制与封装 |
| [Qt for Python](https://www.qt.io/qt-for-python)、[CPython](https://www.python.org/)、[live2d-py](https://github.com/Arkueid/live2d-py)、[PyOpenGL](https://pyopengl.sourceforge.net/) | 桌面界面、设备管理与模型预览 |
| NumPy、SciPy、python-soundfile、librosa 及其他依赖 | 数字音频处理与分析 |

## 发行说明

第三方包保留其自身的许可证与版权声明。Windows 便携版中可查看 `notices`、`engine/LICENSE`、`app/models/Whisper-LICENSE.txt` 及两套 Python 运行目录中的 `*.dist-info`。Qt 以动态链接方式随附，可按兼容版本替换。FFmpeg 以命令行程序单独调用，构建参数可通过 `ffmpeg -version` 查看。

开源软件授权、声音使用授权、角色形象授权、伴奏及影视素材授权各自独立。本项目不会授予第三方作品的额外使用权。

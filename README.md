# AI Mikky Green · Windows 便携桌面版

[下载本分支的 ZIP](https://github.com/NEUstu/AI-Mikky-Green/archive/refs/heads/windows-portable.zip)　·　[完整使用指南](https://github.com/NEUstu/AI-Mikky-Green/blob/main/README.md)　·　[离线组件与版本](https://github.com/NEUstu/AI-Mikky-Green/releases)　·　[项目源码与鸣谢](https://github.com/NEUstu/AI-Mikky-Green/blob/main/CREDITS.md)

**在 Windows 10 / 11 x64 上，先把 ZIP 全部解压到可写的短路径，再双击 `AI Mikky Green.exe`。** 不要单独下载 EXE，也无需手动合并 `payload`。首次启动会校验文件，在同一目录生成 `Studio`。以后仍双击外面的 EXE。程序无需管理员权限。

- **桌面功能**　可直接试听内置的三语配音，预览立绘与 3D，导出 GLB，使用麦克风和声音特效，并将录音导出为 WAV、MP3 或 FLAC。
- **完整功能**　这个约 96 MiB 的桌面包不含推理环境与音色模型。文字配音、录音换声、翻唱、影视换声、视频渲染和人声分离需要另装本版本 01 至 08 号组件。拿到八个 ZIP 后，把它们放在同一文件夹，在工作室右上角选择「设置 → 离线资源」，选中该文件夹。程序会核验大小与 SHA-256，再逐一安装。全部安装后约占 10.7 GB。组件以 Releases 页面实际提供的附件为准。
- **作品**　使用右上角的「作品目录」查看文件。移动或更新程序时，请先备份自己的作品。
- **使用范围**　这是非官方爱好者项目。请仅导入有权使用的本地素材并注明 AI 生成。默认角色由项目提供的截图与新制三维半身模型驱动。六套主题使用 LAPLACE 的静态贴纸和配色。第三方授权说明见解包后的 `Studio/notices` 及 `Studio/CREDITS.md`。

## 文件与验证

`payload/desktop.001` 至 `desktop.029` 按编号相连即为 `AI-Mikky-Green-5.0-Win64.zip`，共 100382198 字节。SHA-256 为 `207e81dfa6dfe26e4bb6eb6fb3405c5778a4f94165f70f5d8723c90fdee264d8`。首启完成后如需释放空间，可以保留整个 `Studio` 目录，直接从其中的同名 EXE 启动。

启动器的 `--verify` 参数只校验分卷，`--self-test` 会准备桌面并以无窗口模式检查界面、音效和三维渲染。退出码 0 表示成功。原始启动器与校验表见 `Portable.cs`、`Blocks.cs`。在本目录打开 PowerShell 即可重建启动器。

```powershell
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /codepage:65001 /target:winexe /platform:x64 /optimize+ /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.IO.Compression.dll /win32icon:app.ico '/out:AI Mikky Green.exe' Portable.cs Blocks.cs
```

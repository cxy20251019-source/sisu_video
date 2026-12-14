# 修改与重建

先按[首页](../README.md)准备环境。所有命令都在仓库根目录运行。修改配音、镜头或音乐前可另建本地分支，以便比较结果。

## 剪辑和字幕

在 [storyboard.json](storyboard.json) 的 `shots` 中修改顺序、镜头长度或转场。每段旁白的 `shotId` 关联镜头，`offsetSec` 是相对该镜头起点的偏移。若只调整入点，无需重新配音。

修改台词时同步修改 `text` 和 `subtitleText`，后者各段拼接后应与前者逐字一致。若需要重新配音，以下命令将文字发送到在线语音合成服务，生成云健配音并更新语音及字幕清单。

```sh
python -m pip install -r requirements-voice.txt
python -B pipeline/narrate_aligned.py
```

修改配音或剪辑节奏后，应重新安排提示音和音乐停顿，再合成检查。

```sh
python -B pipeline/compile_and_render.py --compile-only
python -B pipeline/build_trailer_bgm_sfx.py
python -B pipeline/compile_and_render.py
python -B pipeline/audit.py
python -B pipeline/motion.py
```

`build/qa_report.json` 记录时长、帧率、声道和响度。`build/rev9_sync.json` 核对内嵌字幕字形和配音时序。`build/rev9/cuts.jpg` 汇总切点前后画面。

## Blender 场景

使用 Blender 4.5 LTS。把 Blender 加入 PATH，或设置环境变量 `BLENDER` 为可执行文件完整路径。场景保留动画、相机及内嵌贴图。部分立体文字引用本机的 Times New Roman、Arial、Bahnschrift、楷体和华文楷体，系统字体文件未随仓库分发。在其他系统修改这些文字时，请在字体属性里重新指定可用字体。直接合成使用仓库内的 Noto 字体及预渲染镜头。

```sh
python -B blender/render.py S08 --frame 550 --samples 3
python -B blender/render.py S09
python -B blender/render.py S04b S05 --publish
```

第一条只试渲染一个场景帧，第二条将完整镜头输出到 `build/blender/S09/`。最后一条会更新飞页两侧的镜头文件。飞页在第 343 帧切换为透明背景，叠到 S05 的前 28 帧。分镜重渲染通过帧数检查后，加了 `--publish` 才会替换本地的 `assets/cinema` 文件。此参数不执行网络上传。修改分镜后重新运行合成命令即可。

如果只改语料库穹顶或大模型界面的文字，编辑 [corpus.py](../blender/lettering/corpus.py) 或 [interface.py](../blender/lettering/interface.py)，在备有脚本所列字体的 Windows 环境中执行以下命令。

```sh
python -m pip install fonttools
python -B blender/lettering/corpus.py
python -B blender/lettering/interface.py
```

在 Blender 图像编辑器中，用 `build/blender_tex/` 里的同名 PNG 替换相应图像，重新打包资源、保存场景，再渲染 S13 或 S14。

## 配乐

[score.mid](../assets/audio/score.mid) 可在音乐工作站中编辑。[score_clock.json](../assets/audio/score_clock.json) 保存原配乐写作时的节拍与提示点，独立于成片时间线。当前成片的实际音效位置由 [build_trailer_bgm_sfx.py](../pipeline/build_trailer_bgm_sfx.py) 计算。

```sh
python -B pipeline/music/score.py --midi-only
```

生成的总谱和演奏数据在 `build/music/`。如需从乐谱重新合成原配乐，按[配乐说明](../assets/audio/CREDITS.md)准备音库，将 `SISU_SOUNDFONT` 和 `SISU_FLUIDSYNTH` 分别指向音库文件、FluidSynth 可执行文件。

```sh
python -B pipeline/music/score.py
python -B pipeline/music/master.py --publish
```

第二条命令更新原配乐 `assets/audio/bgm_original.wav`，随后重新运行本页的音乐提示与合成步骤。只有配乐和音效合成后的 `bgm_trailer_master.wav` 进入最终混音。

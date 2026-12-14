# 未完之书

上海外国语大学建校七十七周年短片 · 家国同心

**02:27.3**　1920 × 1080　30 fps　立体声　中文字幕

从上海俄文学校的夜读灯，到同传席上写下的“相知”，这部短片讲述几代上外人怎样读懂世界，又怎样把中国的故事讲给世界听。

[下载成片](https://media.githubusercontent.com/media/cxy20251019-source/sisu_video/main/outputs/final.mp4)　·　[读旁白](docs/narration.md)　·　[看分镜](docs/storyboard.json)　·　[修改与重建](docs/production.md)

## 接手工程

| 我要做什么 | 从哪里开始 |
| --- | --- |
| 看成片、取字幕 | [outputs](outputs) 中的 MP4 已内嵌字幕，单独的 [SRT](outputs/captions.srt) 供编辑使用 |
| 修改台词、镜头顺序、转场 | [分镜和台词](docs/storyboard.json) 决定剪辑，[素材清单](manifests) 负责关联媒体、词语时间与字幕 |
| 改场景、镜头或灯光 | [Blender 源文件](blender/scenes) 与下方镜头表对应，贴图已打包进场景 |
| 替换单个分镜 | [15 个无字幕镜头](assets/cinema) 按镜头编号命名，可直接进入剪辑软件 |
| 重配音乐和人声 | [逐段配音](assets/audio/voice) · [MIDI 总谱](assets/audio/score.mid) · [配乐与音效](assets/audio) |
| 合成、查字幕同步 | [合成程序](pipeline/compile_and_render.py) · [声画校验](pipeline/audit.py) |

## 下载与合成

先安装 Git LFS、Python 3.11 或更新版本，以及带有 libx264、libass 的 FFmpeg 和 ffprobe。推荐 Python 3.13。仅用现有镜头重新合成时无需 Blender，也无需联网配音。

```sh
git lfs install
git clone https://github.com/cxy20251019-source/sisu_video.git
cd sisu_video
git lfs pull
git lfs fsck
python -m pip install -r requirements.txt
python -B pipeline/compile_and_render.py --compile-only
python -B pipeline/compile_and_render.py
python -B pipeline/audit.py
```

先用 `--compile-only` 核对素材、时长及字幕。完整合成通过检查后更新 `outputs/final.mp4` 和 `outputs/captions.srt`。中间文件与检测报告写入未跟踪的 `build/`。如下载到的媒体文件只有几百字节，请在仓库根目录执行 `git lfs pull`。

## 镜头索引

帧号按 Blender 场景计，首尾帧均包含在内。分镜素材保留剪辑所需余量，最终时长以时间线为准。

| 镜头 | 内容 | 可编辑场景 | 源帧 |
| --- | --- | --- | --- |
| S01、S02 | 星空与《俄文读本》 | [S01_S02](blender/scenes/S01_S02.blend) | 1–258、259–570 |
| S03 | 1949 年冬的窗灯 | [S03](blender/scenes/S03.blend) | 1–264 |
| S04b | 灯下笔记 | [S04b](blender/scenes/S04b.blend) | 1–291 |
| S04b → S05 | 书页遮挡与飞出 | [飞页](blender/scenes/S04b_page.blend) | 292–342，343–370 叠到下一镜 |
| S05 | 松江校园 | [S05](blender/scenes/S05.blend) | 1–294 |
| S07、S08 | 古文字展柜与“说、记、译” | [S07_S08](blender/scenes/S07_S08.blend) | 1–426、427–744 |
| S09 | 同传席与红笔 | [S09](blender/scenes/S09.blend) | 1–276 |
| S11 | 译词卡与光桥 | [S11](blender/scenes/S11.blend) | 1–282 |
| DC01 | 地球仪 | [DC01](blender/scenes/DC01.blend) | 1–264 |
| S13 | 多语种语料库 | [S13](blender/scenes/S13.blend) | 1–360 |
| S14 | 语言科学大模型展厅 | [S14](blender/scenes/S14.blend) | 1–405 |
| S17 | 晨光中的校园 | [S17](blender/scenes/S17.blend) | 1–258 |
| S16 | 翻开的书页 | [S16](blender/scenes/S16.blend) | 1–306 |
| S18 | 片名与落版 | [S18](blender/scenes/S18.blend) | 1–294 |

## 资料口径

[学校简介](https://www.shisu.edu.cn/about/introducing-sisu/index.html)所列授课语种为 54 种。[语料资源建设资料](https://info.shisu.edu.cn/ad/b0/c177a44464/page.htm)所述标准化语料资源覆盖 50 余个语种。展厅和译例为概念演示。早期校史参考[首任校长姜椿芳](https://wmcj.shisu.edu.cn/15/e9/c992a5609/page.htm)和[建校初期的四则故事](https://info.shisu.edu.cn/72/aa/c177a29354/page.htm)。

[配乐与音库说明](assets/audio/CREDITS.md) · [字体许可](assets/fonts/OFL.txt)

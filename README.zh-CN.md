# CutKit

[![selftest](https://github.com/brandup-academy/cutkit-ai/actions/workflows/test.yml/badge.svg)](https://github.com/brandup-academy/cutkit-ai/actions/workflows/test.yml)

[English](README.md) · 中文

不会剪辑的人，也能用一句话做出一条广告短片：AI 助手写方案，Bloomway 生成画面和声音，这个工具包负责剪辑。
它也可以单独使用：一个项目文件，做出带字幕、转场、特效、音乐和音效的短视频。底层只有 ffmpeg 和 Python，
所以 Claude Code、Codex 或你自己敲命令都能用。除了下面两张预览图，仓库里不含任何画面、音乐或字体。

<img src="docs/media/cutkit-showreel.gif" height="292" alt="CutKit 剪出的 16:9 AI 展示片"> <img src="docs/media/cutkit-demo.gif" height="292" alt="CutKit 剪出的 14 秒竖屏咖啡广告：五个镜头加打字机字幕">

*左：16:9 展示片。右：14 秒 9:16 产品广告。两条都是 CutKit 各用一个项目文件剪出来的：镜头、字幕、配乐和音效。画面由 AI 生成，Kopi Pagi 是虚构品牌。*

## 它能做什么
| 能力 | 说明 |
|---|---|
| 画幅 | `9:16` 竖屏、`16:9` 横屏、`4:5` 信息流、`1:1`，或任意 `[宽, 高]` |
| 镜头 | 截取、裁切位置、推近、变速、倒放、静态图 |
| 画面特效 | 调色（grade / warm / cool / bw）、暗角、颗粒、锐化、闪白、抖动、色差故障、镜像 |
| 转场 | 19 种：淡入淡出、闪白、滑动、擦除、圆形展开、像素化、缩放等 |
| 字幕卡 | 任意 ttf/otf/ttc 字体，中英文分别指定，强调色，自动留安全边距，淡入或滑入 |
| 动态文字 | 打字机、逐词弹出、逐词高亮、卡拉 OK（描边、逐词亮起）、整体弹入、彩色色块逐行擦入，以及电影感字幕（从虚到实、字距渐开、柔光） |
| 自动字幕 | 识别中文、英文、马来语等的语音，每个词说到时才亮起或出现，并可导出 .srt（可选功能） |
| Logo | 放在任意角落或居中，可只在结尾出现 |
| 品牌片头片尾 | 字母逐个弹出、光晕、强调线的动画标题，用 Python 直接画出（也可选用 HyperFrames） |
| 录屏 | 自动剪掉画面不动又没人说话的空档；用高亮框指出按钮或输入框 |
| 配音工具 | 列出每段说话、缩短太长的停顿、把一条配音调到指定长度（音调不变）、按句切开 |
| 卡点 | 找出音乐的节拍，把每个剪辑点移到最近的拍子上 |
| 改稿和版本 | 输入观众说的时间（如“0.47”）就知道那一秒是哪个镜头；每一版都保留，并记下改了什么 |
| 质量提醒 | 字太小、字太多来不及读、镜头太短、同一段画面或文字用了两次、字幕互相重叠或压到 logo、logo 没有透明背景、晃动和闪白用太多、声音超出片尾被截断、硬盘空间不足时，出片时会提醒 |
| 一句话广告 | 4 个广告配方、品牌资料文件、先看分镜预览、生成前报价 |
| 音乐 | 选起点、音量，自动淡入淡出 |
| 音效 | 按时间点放入，音效响起时自动压低音乐 |
| 配音 | 单独一轨：每句配音响起时，音乐和音效自动让路 |
| 音量 | 所有音频统一成立体声，成片统一到 -14 LUFS（Instagram、TikTok、YouTube 的播放音量） |
| 检查 | 不看片也能核对：尺寸、文件大小、音量（每秒和 LUFS）、画面冻结、短暂卡顿、带时间的画面网格，以及“听”成片、确认每句配音都在该出现的时间被听到（可选） |

运行 `python3 scripts/build.py --list` 可以看到全部特效和转场的名字。

## 自动字幕（可选）

```bash
pip install faster-whisper
python3 scripts/captions.py 口播.mp4 --out captions.json --srt 口播.srt --hint "品牌名, WhatsApp"
```
然后在项目文件里加上 `"captions": {"file": "captions.json", "anim": "highlight"}`。
第一次运行会下载语音模型（默认 `small`，约 0.5 GB）。品牌名、人名容易听错：用 `--hint` 提前告诉它，剩下的错字用 `--fix "错=对"` 改。发布前请读一遍字幕。

## 品牌片头片尾

```bash
python3 scripts/motion.py intro.mp4 --title "BrandUp Academy" --kicker "AI VIDEO LAB" --subtitle "Learn AI. Create better content."
```
也可以直接写进项目文件的镜头里：`{"motion": {"title": "...", "kicker": "...", "subtitle": "..."}, "dur": 3}`，见 `examples/motion_project.json`。
默认用 Python 画，不需要另外安装。想用 HyperFrames 渲染，加 `--engine hyperframes`（或在镜头里写 `"engine": "hyperframes"`），这需要 Node.js 22+、ffprobe 和网络。详见 [docs/RESOURCES.md](docs/RESOURCES.md)。

## 一句话做广告

```bash
python3 scripts/ad.py recipes                          # 看有哪些广告配方
python3 scripts/ad.py new "帮我的冷萃咖啡做一条 15 秒广告" --recipe product_showcase_15s --dir ads/kopi
python3 scripts/ad.py check ads/kopi                   # 检查方案，列出还要生成什么、大约多少 Sparks
python3 scripts/ad.py build ads/kopi                   # 出片；还没生成视频的镜头先用分镜图顶上
```

流程是：一句话加两三个问题 → AI 助手按配方写出分镜和文案（`plan.json`）→ 先生成便宜的分镜图，出一条预览片给你确认
→ 确认并同意费用后再生成视频、配乐、配音、音效 → 自动剪好并检查。
`examples/ad_example/` 是一份写好的示例方案。`scripts/ad.py` 自己不会花任何额度，生成由你或 AI 助手在 Bloomway 里完成。

配方在 `recipes/`，是通用的广告结构，可以改成你自己的。品牌资料照 `brand.example.json` 写一次，之后每条广告自动套用。
`prices.example.json` 里是示例价格，请按 Bloomway 当前显示的价格修改。

## 它不是什么
它不是 CapCut：没有界面、没有时间线预览、没有贴纸模板、没有关键帧动画、没有美颜和抠像。
选哪个镜头、放在哪一秒，要你或 AI 助手来决定；它负责把决定准确地执行出来，并且可以重复执行。

## 安装
准备好 [Claude Code](https://claude.com/claude-code) 或 Codex，把这句话贴进去（两边通用）：

> Install CutKit from https://github.com/brandup-academy/cutkit-ai and run its self-test.

也可以自己运行安装命令（需要 Python 3.9+）：
```bash
# Mac / Linux
curl -fsSL https://raw.githubusercontent.com/brandup-academy/cutkit-ai/main/install.sh | sh
```
```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/brandup-academy/cutkit-ai/main/install.ps1 | iex
```
安装脚本会自己找出你用的是哪个助手，把 CutKit 装成它的 skill：Claude Code 装在 `~/.claude/skills/cutkit-ai`，Codex 装在 `~/.agents/skills/cutkit-ai`，两个都有就都装。它会装好 Pillow、numpy 和自带 ffmpeg 的 `imageio-ffmpeg`，加上自动字幕（Whisper 语音识别，通过 `faster-whisper`），然后制作短片并运行自测。必测项应显示 `PASS`，字幕回读测试可能显示 `SKIP`。约 0.5 GB 的语音模型不会在安装时下载，第一次要字幕时才下载。再运行一次同一条命令就是更新，你的私有偏好会保留。

可选设置（写在命令前）：`CUTKIT_AGENT=claude|codex|both` 自己指定助手；`CUTKIT_SUBTITLES=0` 不装自动字幕和配音检查；`CUTKIT_DIR=/某个文件夹` 装到别的位置。

装好后开一个新对话，直接说你要的广告。在 Codex 里先输入 `$cutkit-ai` 选择这项技能。给 AI 助手看的安装步骤在英文 README 的 Quick start 里。

**手动安装**

Codex 用户把下方安装路径改成 `~/.agents/skills/cutkit-ai`。
```bash
git clone https://github.com/brandup-academy/cutkit-ai.git ~/.claude/skills/cutkit-ai
pip install pillow numpy imageio-ffmpeg
pip install faster-whisper   # 自动字幕和配音检查（Whisper 语音识别）
```
已经装了 ffmpeg 就不需要 `imageio-ffmpeg`。也可以用环境变量 `FFMPEG` 指定 ffmpeg 的路径。以后更新：在那个文件夹里运行 `git pull`。
以前装在 `promo-video-editing` 文件夹的，可以照常使用和更新，或者把文件夹改名为 `cutkit-ai`。

## 三分钟上手
```bash
python3 scripts/selftest.py
```
这条命令会生成一套无版权的练习素材，做出一条 8 秒竖屏视频，并自动核对结果。成片在 `examples/out/demo_9x16.mp4`。

```bash
python3 scripts/build.py examples/fx_project.json
```
这条做出横屏的特效和转场演示，成片在 `examples/out/fx_16x9.mp4`。

## 文件
| 文件 | 作用 |
|---|---|
| `scripts/ad.py` | 一句话广告：建方案、检查和报价、出片 |
| `scripts/build.py` | 一键成片 |
| `scripts/anim_text.py` | 动态文字 |
| `scripts/captions.py` | 自动字幕（可选）；去掉 Whisper 在片尾编出来的“字幕志愿者”“谢谢观看” |
| `scripts/motion.py` + `motion/` | 品牌片头片尾（Python，或 HyperFrames） |
| `scripts/check.py` | 检查成片：画面网格、卡顿、音量、配音 |
| `scripts/listen.py` | 发布前自己看、自己听：本机网页，每个要核对的时间点一个按钮 |
| `scripts/locate.py` | 查成片某一秒是什么内容 |
| `scripts/vo.py` | 配音：录之前估算文案时长（每秒 5.2 字）、分段、缩短停顿、调长度、按句切开 |
| `scripts/teardown.py` | 拆参考视频：帧图、文字稿、每 10 秒几刀、`style.md`；给了数据还算分享/点赞比和钩子位置 |
| `scripts/review.py` | 发布后复盘：每条视频的比率、最好和最差、下一条要改的 3 点 |
| `scripts/beats.py` | 音乐节拍，剪辑点卡到拍子上 |
| `scripts/trim_idle.py` | 剪掉录屏里的空档 |
| `install.sh` / `install.ps1` | Mac/Linux 和 Windows 的一键安装 |
| `scripts/make_card.py` | 单独画一张字幕卡 |
| `scripts/mix_sfx.py` | 给已有视频加音效 |
| `scripts/cut_clip.py` | 截一段无声片段，拿去 AI 工具生成音效 |
| `scripts/find_offset.py` | 找出录屏和原片之间的错位 |
| `docs/TUTORIAL.md` | 分步教程 |
| `docs/PROJECT_FORMAT.md` | 项目文件的全部选项 |
| `docs/RESOURCES.md` | 可以另外安装的工具：配音、网页设计、动态图形 |
| `recipes/` | 广告配方 |
| `brand.example.json` / `prices.example.json` | 品牌资料和价格表的示例 |
| `rules/general.md` | 通用剪辑规则 |
| `rules/my-preferences.example.md` | 个人偏好的写法示例 |
| `AGENTS.md` / `SKILL.md` | 给 Codex / Claude Code 的说明 |

## 封面、文案与质量关卡

- **封面：** `scripts/cover.py` 按清晰度、亮度和对比度挑出最好的一帧（跳过已有字幕卡的画面），把标题放在 Instagram 主页九宫格会显示的中间 3:4 区域内。`--candidates` 输出六个候选帧供挑选。`--into out.mp4` 会把封面放在视频第一帧（WhatsApp、Facebook 的链接预览显示的就是第一帧）。
- **压缩版：** `scripts/export.py --web` 输出 720p 网页版；`--max-mb 16` 压到聊天软件或上传表格的大小限制以内。
- **文案：** `scripts/post.py` 按平台（Instagram、Facebook、TikTok、YouTube Shorts、小红书）建立贴文，由 AI 助手根据项目里的内容写开头、正文、行动号召和话题标签；`post.py check` 按各平台的字数与标签上限检查，并检查视频本身：前 1.5 秒有字、无声也看得懂、时长、封面。这是上限与常见做法的检查清单，不保证流量。
- **质量关卡：** `check.py --gate` 只有在没有失败、没有警告时才通过，没有可放宽的选项，并记录每个版本；新版本变差时会指出该退回哪个版本，避免长时间修改越改越差。

## Reels：拆片、口播剪辑、交付检查、体检

- **拆片：** `teardown.py ref.mp4` 测量参考视频（每 10 秒几刀、镜头长度、第一句话出现时间、语速、响度），输出帧图和带时间的文字稿，并建立 `style.md`，由 AI 助手看帧图补完，之后的剪辑照着做。给它点赞数、分享数和钩子出现的秒数，它会判断这条是不是靠转发传播，以及我们的钩子该在第几秒出现。
- **发布后复盘：** 把每条已发视频的数据填进 `stats.csv`；`review.py report` 比较完播、划走、分享、收藏、涨粉这些比率，最后写出下一条要改的 3 点，规划下一条之前用 `review.py next` 读出来。
- **口播自动剪辑：** `jumpcut.py talk.mp4` 按声音本身规划剪辑：去掉停顿、去掉重说的句子（NG）、每一刀落在整帧上、隔一段推近 10%。先给你看剪辑方案再渲染；`--render --captions` 加上在声音出现后 1–2 帧才出现的字幕。
- **交付检查与体检：** `check.py --spec ig` 按 Reels 规格检查文件；`reelcheck.py` 给前 3 秒、安全区文字和节奏打分，并留位置写 3 个新开头。

## 已知范围
- 在 macOS、ffmpeg 7.1、Python 3.9 上测试过。剪辑脚本是纯 Python；只有安装脚本是 shell / PowerShell。
- Windows 和 Ubuntu：每次推送代码，GitHub Actions 会用 Python 3.11 自动运行自测 `scripts/selftest.py`，做出 8 秒演示片、动态文字示例和一句话广告示例，并核对尺寸、时长和声音，也会测试查时间、版本、画面网格、缩短配音停顿、色块和卡拉 OK 文字、Python 片头、找节拍、剪录屏空档和高亮框。语音识别在 Windows 和 Ubuntu 上只测试能否加载，真正的字幕回读和配音检查在 macOS 上测试；HyperFrames 片头不在这项自动测试里；Windows 和 Linux 上目前只有这一项测试。
- 动态文字和所有脚本都是本仓库自己的代码，只依赖 Pillow、numpy 和 ffmpeg，没有打包第三方程序。
- 选用 HyperFrames 片头时会调用 [HyperFrames](https://github.com/heygen-com/hyperframes)（Apache-2.0），通过 `npx` 在运行时下载，仓库里不包含它。
- 自动字幕和配音检查不是 CutKit 自己的技术：用的是 OpenAI 的 Whisper 语音识别，通过 [faster-whisper](https://github.com/SYSTRAN/faster-whisper) 调用（两者都是 MIT 许可）。安装脚本默认从 PyPI 装上它；它和语音模型都不在本仓库里。
- 剪辑、混音和编码由 [FFmpeg](https://ffmpeg.org)（LGPL/GPL）完成，通过 [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg)（BSD-2-Clause）安装，同样不在本仓库里。
- 字体不随仓库提供。不指定时会找系统里的字体；请使用你有权使用的字体。
- `check.py` 是测量，不能代替人耳试听。发布前请自己播放一遍：`python3 scripts/listen.py video.mp4 --at "0:12 片尾卡上的价格"` 会在本机打开一个网页，每个要核对的时间点一个按钮（用 `--srt` 则每句字幕一个按钮）。

## 第三方许可与发布流程

CutKit 的代码使用 [MIT 许可证](LICENSE)。另行分发第三方组件时，请按实际分发版本核对其条款。例如，分发 HyperFrames 时须附上 Apache-2.0 许可证，保留适用的版权和 NOTICE 声明，并在改动过的文件中注明修改。分发 FFmpeg 时还要核对该构建启用的编解码器及相应许可。[HyperFrames 许可证](https://github.com/heygen-com/hyperframes/blob/main/LICENSE) · [FFmpeg 许可说明](https://ffmpeg.org/legal.html)

[Hypit](https://github.com/hypit-ai/hypit/blob/main/LICENSE) 是可供团队另行评估的工具。其许可允许内部制作和为客户制作成片。为商业利益向第三方提供 Hypit 或其衍生软件（含随付费产品打包），或向第三方托管提供其功能，须事先取得 Hypit.AI 书面商业授权。交付成片时，素材权利和第三方生成服务条款仍然适用。

当前交付物是导出的视频。发布前，由账号负责人看完成片、试听声音、核对字幕与素材使用权，再确认并手动发布。Instagram 账号更新追踪和 API 发布属于后续规划。

## 配合 Bloomway 使用

这个工具包负责"剪"。画面、音乐和音效可以用 [Bloomway](https://bloomway.ai/?ref=BWUF5CQXX) 生成，镜头可以先用 Bloomway 开源的 [World Director](https://github.com/bloomway-ai/bloomway-world-director) 预演。

| 步骤 | 用什么 | 产出 |
|---|---|---|
| 1. 预演 | [Bloomway World Director](https://github.com/bloomway-ai/bloomway-world-director)（开源，MIT），可以[直接在浏览器里试](https://bloomway-ai.github.io/bloomway-world-director/) | 低模场景、角色走位、镜头路径 |
| 2. 生成画面和音乐 | [Bloomway](https://bloomway.ai/?ref=BWUF5CQXX) 网页工作台，或通过 MCP 让 AI 助手调用 | 每个镜头的视频、配乐 |
| 3. 生成音效 | `scripts/cut_clip.py` 截 6 秒无声片段，交给 Bloomway 的视频生成音效 | 和画面对得上的音效 |
| 4. 成片 | `scripts/build.py` 一个项目文件出片，`scripts/check.py` 检查 | 9:16 或 16:9 成片 |

World Director 做的是预演用的低模画面，不是最终成片；最终画面在 Bloomway 里生成。使用 Bloomway 生成的内容请遵守 Bloomway 的使用条款。
本页的 Bloomway 链接是 BrandUp 的推荐链接：通过它注册，第一次付费目前可减 9%；我们可能获得佣金。

**案例：** [BLOOMWAY RUN](https://bloomway-run.vercel.app) 是一个能玩的 AI 电影游戏，画面和配乐由 Bloomway 生成，宣传片用这套流程剪辑和配音效。

## 参与贡献

欢迎提交新的广告模板（recipe）、文档修正、翻译和问题报告。新增模板的方法和提交前要跑的检查，见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 用 Claude 制作

CutKit 用 Claude Code 开发，使用的模型是 Claude Opus 5.5 和 Claude Fable 5.2。

## 关于

**[BrandUp Academy](https://www.brandupdesignmarketing.com/zh/academy/)** 是马来西亚广告公司 BrandUp Design Marketing 的培训品牌。这家公司为品牌策划、制作并投放 Facebook 与 Instagram 广告，课程由它的教学团队授课。
学院目前只提供线上课程：**AI 视频与剧情短片大师课**（录播课）。课程内容见[课程页面](https://www.brandupdesignmarketing.com/zh/academy/#masterclass)。这个工具包是 [AI 广告工具包](https://www.brandupdesignmarketing.com/zh/academy/ai-tools/)流程里"自动剪辑"那一步的开源工具。

*Learn AI. Create better content. Grow your brand.*

MIT 许可证 © 2026 BrandUp One Sdn Bhd

### 一句话做 Reel

说出这条 Reel 讲什么，CutKit 会写好分镜文件、配音（可选，MiniMax）、用 HyperFrames 做动画、调好响度、按 Instagram 的交付规格检查，再出封面。

```bash
python3 scripts/reel.py build examples/reel_example/reel.json   # 生成动画项目和时间轴
python3 scripts/reel.py make  examples/reel_example/reel.json   # 渲染、响度、IG 检查、封面
```

**自己的 API key，只填一次：** 在你自己的终端里运行 `python3 scripts/keys.py`，按提示粘贴 MiniMax（或 WaveSpeed）的 key。粘贴时屏幕不显示，会先用一次免费调用测试，然后保存到 `~/.config/cutkit/keys.env`，只有你自己能读。AI 助手只能运行 `keys.py status`，看到「已设置 / 未设置」，永远看不到 key 本身。没有 key 也能出片：不配音（配音乐），或者用你自己录的声音（`"voice": {"provider": "files", ...}`）。

**教学 Reel：「4 个重点 + CTA」**（`"format": "teach_points"`，见 `examples/teach_example/reel.json`）：开头钩子叠在画面上，2–5 个编号重点跟着配音一行行亮起，可选的「翻车 → 改正」示范（错误标签会被划掉），最后是打字评论关键词的结尾卡。 可选真人出镜：用你自己已有的对口型片段，或用你自己的照片通过 WaveSpeed 生成（`python3 scripts/reel_teach.py presenter reel.json` 先报价，加 `--go` 才会生成并扣费）。

第一个版式是「**错误 → 改正**」：开头钩子，最多三个错误用两部手机对比（左边红 ✕，右边绿 ✓），可选的解决方案卡，最后是打字评论关键词加你的 logo。颜色、logo、字体来自你的品牌设定。第二个版式是「**步骤清单**」：开头列出 3 到 6 个步骤，之后每步一个画面，带进度点、素材框、弹出的标签和打勾印章，可选「先收藏」总结卡，最后是同样的片尾卡（`examples/reel_steps_example/reel.json`）。同一段素材在最近五条 Reel 里用过会提醒你。每条 Reel 还会按同一个文件自动出一张设计好的海报封面：两行大标题、带 ✓ 印章的画面框、步骤标签、留言关键词和 logo，全部放在 Instagram 主页网格显示的 3:4 范围内。渲染需要 Node.js 22+ 和 ffprobe，安装脚本会自动准备（`python3 scripts/setup_video.py --install`：从 nodejs.org 下载官方 Node.js 装进你自己的文件夹，FFmpeg 用 Homebrew 或 winget 安装），HyperFrames 第一次渲染时会下载无界面 Chrome。

### 音乐与音效设计
`scripts/music.py` 按节奏、能量、情绪和授权，从你自己的音乐库里挑背景音乐；在切点和字卡上规划音效；还能输出不带音乐的版本，方便在 App 里加热门音乐。每首歌标记为 `commercial`（可商用）、`social`（只能在平台内使用）或 `unknown`（未确认）；只有 `commercial` 会被放进视频文件。它不会下载音乐，也不知道当前什么音乐在流行。

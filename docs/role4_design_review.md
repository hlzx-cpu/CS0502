# 展示页三版审阅

首版已选定 C 版继续交接：宋体、标题加粗、整页浅色扎染背景、浅色圆角按钮和图片细边框。背景参考用户提供的 `兰科PPT_斜向扎染背景.png`，原文件复制到 `src/app/backgrounds/tie-dye.png` 作为页面素材。以下保留三个方向的设计记录。

## 打开与比较

运行导出命令后，`开始审阅.html` 默认打开选定的 C 版；`设计方案.html` 保留早期三版比较。媒体采用相对路径读取仓库归档，不要单独移动 HTML 文件。共享启动位置见 `docs/role4_release.md`。

| 版本 | 排版选择 | 适合的展示方式 |
| --- | --- | --- |
| A 白色画廊 | 居中导航，对称图像，宋体标题、微软雅黑正文 | 以图片为主的课堂讲述 |
| B 深色放映室 | 深色背景，左侧控制，右侧宽幅图像，统一微软雅黑 | 投影、频繁切换与视频演示 |
| C 图像档案 | 固定左侧目录，不对称图像，宋体标题、微软雅黑正文 | 按目录逐项审阅、解释实验 |

三版均支持实验组、样本、第 0–5 轮、四种静态分析视图；视频支持四个动作、第 0–3 轮、并排播放及关键帧光流图。资料页提供指标与 P11/P12 配图。描述折叠，资料独立，避免所有信息同时堆在一页。

导出命令：

```powershell
uv run --locked --group vision python -m src.app.export_exhibition
```

源模板在 `src/app/exhibition.html`，导出器在 `src/app/export_exhibition.py`。Streamlit 原有功能继续保留，样式同步为宋体标题、微软雅黑正文与中性色；三版前端待本人选定后再确定最终入口。

## 本次设计参考

- [Apple 中国官网](https://www.apple.com.cn/)：检查了实际页面截图，参考图像优先、清晰主标题与简洁导航。
- [NVIDIA 中国官网](https://www.nvidia.cn/)与[华为消费者官网](https://consumer.huawei.com/cn/)：阅读了官网页面结构，参考实验控制和内容分区。B 版没有使用 NVIDIA 标志性的绿色。
- [CHANEL 中国官网](https://www.chanel.cn/cn/)：检查了实际页面截图，参考黑白主色、居中品牌区与简洁图片展示。
- [Dior 中国官网](https://www.dior.cn/zh_cn)与[Saint Laurent 官网](https://www.ysl.com/en-en)：阅读了官网入口与导航结构，作为图像展示和分类导航的参考。

不复制这些品牌的标志、图片和专用字体。本项目使用 Windows 宋体和微软雅黑；若电脑缺少这些字体，则回退到系统衬线或无衬线字体。

## GitHub 设计 skill 与审查参考

- 实际阅读并采用 [Anthropic frontend-design](https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md) 的流程：先确定字体、色彩与布局；以真实内容制作；截图后修正。
- 阅读 [Vercel Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines/blob/main/command.md)，核对控件标签、键盘焦点、媒体说明、深色控件和移动布局。
- 检索了 [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) 的项目介绍；没有安装或执行其工具，不将它描述为已经启用的设计引擎。

## 已做的浏览器检查

三版均已打开并检查桌面截图；修正了 B 版背景/文字主题继承和首屏高度。真实切换确认了组 2 海报第 1 轮的媒体路径；比心第 2 轮可以播放，浏览器返回视频就绪状态 4。C 版另检查了 390 像素窄屏，没有横向溢出。页面观感仍由本人审核决定，以上检查不代表审美已获认可。

真实面板备用录屏仍未补齐，本次没有把演示网页当作录屏交付。

#let primary = rgb("#1B365D")
#let accent = rgb("#2E5C8A")
#let ink = rgb("#1F2937")
#let muted = rgb("#5B6573")
#let tint = rgb("#F4F6FA")
#let rule-color = rgb("#D1DAE5")
#let code-bg = rgb("#EEF2F7")

#let serif-font = ("Georgia", "Noto Serif SC", "SimSun")
#let sans-font = ("Noto Sans SC", "Microsoft YaHei")
#let mono-font = ("Consolas", "Noto Sans SC")

#let finding-box(title: none, body) = {
  block(
    width: 100%,
    breakable: true,
    inset: (left: 11pt, right: 11pt, top: 8pt, bottom: 8pt),
    fill: tint,
    stroke: (left: 2.5pt + primary, rest: 0.4pt + rule-color),
    radius: (right: 2pt),
    above: 0.9em,
    below: 0.9em,
  )[
    #set par(first-line-indent: 0pt, leading: 0.8em, spacing: 0.55em)
    #if title != none [
      #text(font: sans-font, size: 9.5pt, weight: "bold", fill: primary)[#title]
      #v(0.25em)
    ]
    #set text(size: 9.5pt, fill: ink)
    #body
  ]
}

#let academic-table(columns: auto, align: left, header: (), breakable: true, font-size: 8.5pt, ..rows) = {
  block(width: 100%, breakable: breakable, above: 0.75em, below: 0.8em)[
    #set text(font: sans-font, size: font-size, fill: ink)
    #set par(first-line-indent: 0pt, leading: 0.6em, justify: false)
    #table(
      columns: columns,
      align: align,
      inset: (x: 5.5pt, y: 4.5pt),
      stroke: (x, y) => (
        top: if y == 0 { 1.2pt + primary } else if y == 1 { 0.7pt + primary } else { 0.35pt + rule-color },
        bottom: 0.35pt + rule-color,
      ),
      fill: (x, y) => if y == 0 { tint } else { none },
      table.header(
        ..header.map(cell => text(weight: "bold", fill: primary)[#cell]),
      ),
      ..rows.pos().flatten(),
      table.hline(stroke: 1.2pt + primary),
    )
  ]
}

#let report-figure(path, caption, width: 96%) = {
  figure(
    block(
      width: 100%,
      inset: (top: 4pt, bottom: 2pt),
      image(path, width: width),
    ),
    caption: caption,
    gap: 0.65em,
  )
}

#let project-report(
  title: "",
  subtitle: "",
  course: "",
  institution: "",
  date: "",
  kpis: (),
  body,
) = {
  set document(title: title, author: "CS0502 项目小组")
  set text(
    font: serif-font,
    size: 10.5pt,
    fill: ink,
    lang: "zh",
    region: "cn",
  )

  show raw.where(block: false): it => box(
    fill: code-bg,
    inset: (x: 3.5pt, y: 1.5pt),
    outset: (y: 1pt),
    radius: 2pt,
    text(font: mono-font, size: 8.8pt, fill: primary)[#it],
  )

  show link: set text(fill: accent)

  // 封面页
  page(
    paper: "a4",
    margin: (x: 24mm, top: 26mm, bottom: 22mm),
    header: none,
    footer: none,
  )[
    #set par(first-line-indent: 0pt, justify: false)
    #text(font: sans-font, size: 10.5pt, weight: "medium", fill: accent, tracking: 0.08em)[
      #institution · #course
    ]
    #v(0.8em)
    #line(length: 100%, stroke: 2.2pt + primary)
    #v(3.2em)

    #text(font: sans-font, size: 28pt, weight: "bold", fill: primary)[#title]
    #v(0.9em)
    #text(font: sans-font, size: 13.5pt, weight: "medium", fill: muted)[#subtitle]

    #v(2.6em)
    #block(
      width: 100%,
      fill: tint,
      inset: 14pt,
      radius: 3pt,
      stroke: 0.5pt + rule-color,
    )[
      #set text(font: sans-font, size: 9.5pt, fill: ink)
      #grid(
        columns: (1fr, 1fr),
        row-gutter: 8pt,
        column-gutter: 16pt,
        [*课程名称*：计算机科学导论（CS0502）],
        [*报告日期*：#date],
        [*静态实验*：四类图像、四组对照、每序列五轮],
        [*视频实验*：四种单人动作、三轮抽帧传递],
        [*核心工具*：Chinese-CLIP、BGE、RapidOCR、UMAP],
        [*项目仓库*：`hlzx-cpu/CS0502`],
      )
    ]

    #v(2.4em)
    #if kpis.len() > 0 [
      #grid(
        columns: kpis.map(_ => 1fr),
        column-gutter: 10pt,
        ..kpis.map(item => block(
          width: 100%,
          inset: (x: 10pt, y: 11pt),
          stroke: (top: 2pt + accent, rest: 0.4pt + rule-color),
          radius: (bottom: 2pt),
        )[
          #align(center)[
            #text(font: sans-font, size: 18pt, weight: "bold", fill: primary)[#item.value]
            #v(0.25em)
            #text(font: sans-font, size: 8.5pt, fill: muted)[#item.label]
          ]
        ]),
      )
    ]

    #v(1fr)
    #line(length: 100%, stroke: 0.6pt + rule-color)
    #v(0.5em)
    #text(font: sans-font, size: 8.8pt, fill: muted)[
      本报告由五位成员协作完成，覆盖实验设计、多轮传递归档、人工失真归因、高维向量与字符量化、像素视觉分析及交互演示。正文中所有定量指标均由本地公开模型基于正式实验归档复算得到。
    ]
  ]

  // 目录页
  set page(
    paper: "a4",
    margin: (x: 22mm, top: 24mm, bottom: 22mm),
    numbering: "i",
    header: none,
    footer: context align(center)[
      #text(font: sans-font, size: 8.5pt, fill: muted)[#counter(page).display("i")]
    ],
  )
  counter(page).update(1)

  {
    set par(first-line-indent: 0pt)
    text(font: sans-font, size: 15pt, weight: "bold", fill: primary)[目录]
    v(0.4em)
    line(length: 100%, stroke: 1.2pt + primary)
    v(0.6em)
    show outline.entry.where(level: 1): it => {
      v(0.45em, weak: true)
      text(font: sans-font, size: 10pt, weight: "bold", fill: primary)[#it]
    }
    show outline.entry.where(level: 2): it => {
      text(font: sans-font, size: 9.4pt, fill: ink)[#it]
    }
    outline(title: none, depth: 2, indent: 1.4em)
  }

  // 正文页面设置
  let chapter-num = counter("report-chapter")
  set page(
    paper: "a4",
    margin: (x: 20mm, top: 21mm, bottom: 20mm),
    numbering: "1",
    header: context {
      set text(font: sans-font, size: 8.3pt, fill: muted)
      grid(
        columns: (1fr, 1fr),
        align(left)[CS0502 计算机科学导论课程项目报告],
        align(right)[AI 版传话游戏：跨模态多轮传递研究],
      )
      v(-0.45em)
      line(length: 100%, stroke: 0.45pt + rule-color)
    },
    footer: context align(center)[
      #text(font: sans-font, size: 8.5pt, fill: muted)[
        第 #counter(page).display("1") 页 · 共 #counter(page).final().at(0) 页
      ]
    ],
  )
  counter(page).update(1)

  set par(
    justify: true,
    leading: 0.8em,
    spacing: 0.68em,
    first-line-indent: (amount: 2em, all: true),
  )

  set list(indent: 1.4em, body-indent: 0.5em, spacing: 0.45em)
  set enum(indent: 1.4em, body-indent: 0.5em, spacing: 0.45em)

  show heading.where(level: 1): it => {
    pagebreak(weak: true)
    chapter-num.step()
    counter(figure.where(kind: image)).update(0)
    block(width: 100%, sticky: true, above: 0pt, below: 0.9em)[
      #set par(first-line-indent: 0pt)
      #text(font: sans-font, size: 15pt, weight: "bold", fill: primary)[#it.body]
      #v(0.22em)
      #line(length: 100%, stroke: 1.1pt + primary)
    ]
  }

  show heading.where(level: 2): it => {
    block(width: 100%, sticky: true, above: 1.15em, below: 0.55em)[
      #set par(first-line-indent: 0pt)
      #box(width: 3pt, height: 10.5pt, fill: accent, baseline: 1.2pt)
      #h(6pt)
      #text(font: sans-font, size: 11.8pt, weight: "bold", fill: primary)[#it.body]
    ]
  }

  show heading.where(level: 3): it => {
    block(width: 100%, sticky: true, above: 0.85em, below: 0.4em)[
      #set par(first-line-indent: 0pt)
      #text(font: sans-font, size: 10.3pt, weight: "bold", fill: accent)[#it.body]
    ]
  }

  show figure.where(kind: image): set figure(supplement: [图])
  show figure.caption: it => {
    set par(first-line-indent: 0pt, leading: 0.65em)
    text(font: sans-font, size: 8.6pt, fill: muted)[
      #text(weight: "bold", fill: primary)[
        #it.supplement #context [#chapter-num.display("1").#it.counter.display("1")]
      ]
      #h(0.6em)
      #it.body
    ]
  }

  body
}

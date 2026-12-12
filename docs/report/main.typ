#import "template.typ": project-report

#show: project-report.with(
  title: "AI 版传话游戏",
  subtitle: "跨模态多轮传递中的信息保留、语义漂移与失真归因研究",
  course: "计算机科学导论（CS0502）课程项目报告",
  institution: "上海交通大学",
  date: "2026 年 12 月",
  kpis: (
    (value: "5 组", label: "控制变量实验"),
    (value: "240 条", label: "静态图像量化记录"),
    (value: "16 条", label: "动作视频时序记录"),
    (value: "81 条", label: "人工失真归因证据"),
  ),
)

#include "chapters/ch1_background.typ"
#include "chapters/ch2_design.typ"
#include "chapters/ch3_results.typ"
#include "chapters/ch4_conclusions.typ"
#include "chapters/ch5_team.typ"
#include "chapters/ch6_references.typ"
#include "chapters/appendix.typ"

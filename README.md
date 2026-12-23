# 说人话 Skill（`shuorenhua-skill`）

把一股说明书味、播音腔的 AI 草稿，改成有具体画面、长短句自然呼吸、读着还有意思的人话稿，还能**上传你喜欢的范文，贴合你自己的文字风格**（兼顾 X / 小红书 / 抖音）。

## 3 个亮点
- **不乱杀活人口头词**：只要真实场景和经历在场，`顺手`、`其实` 这类正常词根本不拦，专砍假人味骨架（破折号、翻案腔、冒号起手式、齐刷刷的 `1. 小标题：解释` 清单、三连顿号）。
- **内置 HKRR 趣味门禁**：光干净还不够，至少占 `H快乐 / K知识 / R1共鸣 / R2节奏` 里的 2 项才算有意思、能发。
- **自定义范文文风克隆**：把 1~5 篇你喜欢的 `.md` / `.txt` 放进 `samples/`，脚本自动提取文风指纹（段长、分句长、短句比、段尾省句号习惯、表情密度），改稿时直接对比偏差，只学手感不抄原文。

## 目录结构

```text
shuorenhua-skill/
├── SKILL.md                   # 5 条活人感 + HKRR 门禁 + 范文学习流程
├── scripts/
│   └── shuorenhua_check.py    # 零依赖 Python 3 体检脚本（style / check / compare）
├── samples/
│   └── README.md              # 把你喜欢的范文丢这里（默认已被 .gitignore 保护）
├── LICENSE                    # MIT
└── README.md
```

## 快速开始（Python 3.9+，无需装第三方库）

```bash
# 1. 从你喜欢的范文提取文风指纹
python3 scripts/shuorenhua_check.py style --dir samples/

# 2. 单篇体检（支持 x / xhs / douyin，可带 --samples 对比范文偏差）
python3 scripts/shuorenhua_check.py check --file draft.md --platform x --samples samples/

# 3. 改前改后真实对比
python3 scripts/shuorenhua_check.py compare --old before.md --new after.md --platform x --samples samples/
```

## 隐私与安全
`samples/` 目录里的私人范文（除 `README.md` 外）默认被 `.gitignore` 忽略，不用担心误推到公开仓库。

MIT License © 2026 LydiaNotesAI

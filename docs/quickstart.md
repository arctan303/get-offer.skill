# 快速上手与脚本参考（Quickstart）

## 环境要求

- **Python 3.10+**（核心脚本仅使用 Python 标准库，**无需 `pip install` 任何第三方包即可生成 `.docx`、执行审计与管理台账**）。
- _可选_：本地安装 Microsoft Word、WPS（Windows 原生导出 PDF）或 LibreOffice（Windows / macOS / Linux 跨平台导出 PDF）；可选安装 `Pillow`（自动压缩超大证件照）与 `pymupdf`（将 PDF 栅格化为 PNG 供视觉检查）。

## 1. 初始化你的私有求职工作区

```bash
# 将完整工作流（AGENTS.md、Skills、脚本、默认主题）与空白求职库部署到你的私有目录
python scripts/init_workspace.py --target "D:/MyJobHunt"

# 日后拉取上游更新后，安全升级框架文件（绝不覆盖你的 docs/、deliverables/ 和已改过的配置）
python scripts/init_workspace.py --target "D:/MyJobHunt" --upgrade
```

## 2. 编译与定制默认单栏简历

```bash
# 生成紧凑一页版可编辑 .docx（适合直投邮箱、线下双选会、常规上传）
python scripts/build_resume.py \
  --content docs/applications/20261201-structure-resume.md \
  --output deliverables/resume-previews/我的简历_预览.docx

# 生成北森 / Moka 网申高兼容版 .docx（自动将“网申教育栏”注入为独立标准“教育经历”章节）
python scripts/build_resume.py \
  --content docs/applications/20261201-structure-resume.md \
  --output deliverables/resume-previews/我的简历_网申版_预览.docx \
  --mode ats

# 导出 PDF 并校验是否保持在 1 页以内
python scripts/export_pdf.py \
  --docx deliverables/resume-previews/我的简历_预览.docx \
  --pdf deliverables/resume-previews/我的简历_预览.pdf \
  --max-pages 1
```

需要微调字号、行距、页边距或分隔线粗细时，可直接修改工作区内的 `templates/themes/default-zh-single.json`（或在生成的 `.docx` 中用 Word 直接手动调整）。

## 3. 执行去 AI 腔与网申解析审计

```bash
python scripts/audit_resume.py \
  --content docs/applications/20261201-structure-resume.md \
  --docx deliverables/resume-previews/我的简历_预览.docx \
  --forbid "未实测的禁用词"
```

## 4. 三态转正、投递快照与面试调档

```bash
# 预览确认后转正（旧正式版自动带时间戳归档至 archive/resumes/，并刷新首页链接）
python scripts/manage_deliverables.py --workspace . promote \
  --preview deliverables/resume-previews/我的简历_预览.pdf \
  --name "姓名_机械简历.pdf" \
  --source-md docs/applications/20261201-structure-resume.md

# 生成不可变投递快照（带日期与 SHA256 短指纹，供多公司投递台账绑定）
python scripts/manage_deliverables.py --workspace . snapshot \
  --formal deliverables/resumes/姓名_机械简历.pdf

# 收到面试通知时一键调档（查出当时投递快照，并检测投递后事实库是否有变动）
python scripts/manage_deliverables.py --workspace . recall --query "瀚海机器人"

# 当某条项目/实习事实发生更正时，扫描哪些在用简历与面试稿引用了它
python scripts/manage_deliverables.py --workspace . scan-impact --fact "sorting-arm.md"
```

## 5. 开源贡献与隐私自检

若你 fork 本仓库修改框架脚本或提交 PR，推送前请运行：

```bash
python -B -m unittest discover -s tests -v
python scripts/privacy_check.py --root .
```

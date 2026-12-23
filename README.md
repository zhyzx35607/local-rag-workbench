# 本地资料问答工作台

## 项目简介

本地资料问答工作台可在本机导入 PDF、Markdown 和纯文本资料，按项目切换资料集，通过检索、连续问答和可点击引用查阅原文。搜索时可直接选择资料集、确认当前范围，并从命中文档与摘录追溯到原文位置。它还支持多个知识库并排对比、问答收藏和答案导出。资料、索引与笔记默认保存在本机；未配置模型时可使用检索与摘录式回答，配置后也可通过 OpenAI 兼容接口或 Ollama 生成回答。

## 文档导航

- [安装、复现与本地资料使用](#安装复现与本地资料使用)
- [快速开始：安装与运行演示](#快速开始)
- [切换资料集与追溯来源](#切换资料集与追溯来源)
- [功能亮点](#功能亮点)
- [文档问答与检索](#文档问答与检索)
- [按项目建立知识库空间](#按项目建立知识库空间)
- [配置模型服务](#配置模型服务)
- [只在选中文档中检索原文](#只在选中文档中检索原文)
- [只在选定资料中提问](#只在选定资料中提问)
- [从冷启动复现指定来源问答](#从冷启动复现指定来源问答)
- [按来源文件筛选回答引用](#按来源文件筛选回答引用)
- [复制来源上下文引用](#复制来源上下文引用)
- [筛选网页检索片段并导出 Markdown](#筛选网页检索片段并导出-markdown)
- [预览与下载 Markdown 答案卡](#预览与下载-markdown-答案卡)
- [命令行 Markdown 答案导出](#命令行-markdown-答案导出)
- [验证](#验证)

## 安装、复现与本地资料使用

项目要求 Python 3.10 或更新版本。日常使用推荐用 uv 固定到 Python 3.12，再同步开发依赖；下方的 CI 复现段固定使用 Python 3.11，以便与 `.github/workflows/ci.yml` 保持一致：

```sh
uv python install 3.12
uv sync --python 3.12 --dev
```

扫描版 PDF 需要 OCR 依赖，音频资料需要音频依赖。按需额外同步对应功能：

```sh
uv sync --python 3.12 --dev --extra ocr
uv sync --python 3.12 --dev --extra audio
```

要在不复用仓库虚拟环境或 uv 缓存的干净目录中复现当前 HEAD 的导入、问答引用恢复和测试结果，可运行：

```sh
(
  set -eu
  workdir=$(mktemp -d "${TMPDIR:-/tmp}/local-rag-ci-recovery.XXXXXX")
  trap 'rm -rf "$workdir"' EXIT
  export UV_PROJECT_ENVIRONMENT="$workdir/venv"
  export UV_CACHE_DIR="$workdir/uv-cache"
  uv sync --python 3.11 --dev --extra ocr --extra audio --locked
  uv run --no-sync python scripts/smoke_current_head_ci_recovery.py
  uv run --no-sync python scripts/smoke_rag_import_citation_recovery.py
  uv run --no-sync pytest -q
)
```

其中 `smoke_current_head_ci_recovery.py` 验证当前入口的真实 CLI 导入、HTTP 问答和引用原文回看，`smoke_rag_import_citation_recovery.py` 是导入、检索和引用验收的正式 RAG 命名入口，与 CI 使用的 `smoke_import_citation_recovery.py` 共用同一套真实 CLI、SQLite 和 HTTP 校验。两个脚本均使用临时数据库并在结束时清理；任一命令退出失败都应先查看该命令的异常输出，再判断修复是否完成。

下面的命令演示本地资料从导入到检索、问答和引用核对的完整路径。仓库附带三份简体中文样例资料：`examples/question_source_filters/差旅报销制度_2024版.md`、`examples/question_source_filters/差旅报销制度_2025版.md` 和 `examples/question_source_filters/会议室使用须知.md`。

```sh
uv run rag-workbench collection create zh-citation-demo
uv run rag-workbench collection add zh-citation-demo examples/question_source_filters/差旅报销制度_2024版.md
uv run rag-workbench collection add zh-citation-demo examples/question_source_filters/差旅报销制度_2025版.md
uv run rag-workbench collection add zh-citation-demo examples/question_source_filters/会议室使用须知.md
uv run rag-workbench documents --collection zh-citation-demo
uv run rag-workbench search "国内公务出差住宿报销上限" --collection zh-citation-demo --source "差旅报销制度_2025版.md"
uv run rag-workbench ask "国内公务出差住宿报销上限是多少？" --collection zh-citation-demo --format json
uv run rag-workbench ask "国内公务出差住宿报销上限是多少？" --collection zh-citation-demo --source "差旅报销制度_2025版.md" --format json
uv run rag-workbench serve
```

`search` 和 `ask` 均可通过 `--collection` 指定资料集，省略时使用 `default`；用 `--source` 限定来源文件，重复传入可选择多份资料。不传 `--source` 时检索该资料集的全部资料，选定范围内没有命中时不会自动扩大范围。`search` 直接显示匹配的原文片段，不生成回答；`ask --format json` 返回 `sources` 列表，其中包含原文摘录、来源文件、资料集和 `/source/{id}` 地址。启动 `serve` 后可点击回答中的来源，或直接访问该地址核对原文。

默认 SQLite 数据库为 `~/.local/share/local-rag/collection.sqlite3`。需要隔离本次复现或演示的数据时，先设置 `LOCAL_RAG_DB`，再让导入、检索、问答和 `serve` 使用同一值：

```sh
export LOCAL_RAG_DB=./zh-citation-demo.sqlite3
```

Windows PowerShell 可使用 `$env:LOCAL_RAG_DB=".\zh-citation-demo.sqlite3"`。退出服务不会删除数据库，改用另一个路径会连接到新的空资料库。

## 快速开始

### 从没有开发环境的电脑开始

项目需要 Git、[uv](https://docs.astral.sh/uv/) 和 Python 3.10 或更新版本。下面让 uv 安装 Python 3.12，无需预先安装系统 Python。已有 Git 和 uv 时可直接跳到“获取项目”。

**macOS**：先安装 Git 命令行工具；若系统弹出安装窗口，完成后再继续。

```sh
xcode-select --install
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Ubuntu / Debian**：

```sh
sudo apt-get update
sudo apt-get install -y git curl ca-certificates
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Windows PowerShell**：

```powershell
winget install --id Git.Git -e --source winget
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

其他系统可按 [Git 安装说明](https://git-scm.com/downloads)和 [uv 安装说明](https://docs.astral.sh/uv/getting-started/installation/)操作。安装后重新打开终端，确认 `git --version` 和 `uv --version` 都能运行。

**获取项目**：以下命令在 macOS、Linux 终端和 Windows PowerShell 中都可使用。

```sh
git clone https://github.com/zhyzx35607/local-rag-workbench.git
cd local-rag-workbench
uv python install 3.12
uv sync --python 3.12
```

安装过程需要网络下载 Python 和依赖。后续命令均在仓库根目录执行；项目使用 uv 管理虚拟环境，无需手动激活。普通文本资料的导入、检索和摘录式回答不需要模型密钥、浏览器测试组件或 OCR；扫描 PDF 的依赖见[扫描 PDF 与 OCR](#扫描-pdf-与-ocr)。

### 一键运行演示

完成安装并进入项目目录后，运行一条命令即可导入内置演示资料并启动网页工作台：

```sh
uv run rag-workbench serve --demo
```

浏览器会自动打开 `http://127.0.0.1:8000`。如果没有自动打开，可手动访问该地址。演示资料会导入默认知识库，可直接在页面中提问。按 `Ctrl+C` 停止工作台。

### 验证当前版本

在仓库根目录执行以下命令安装开发依赖，并验证当前入口的导入、问答和原文引用，再运行测试套件。命令通过 uv 执行，无需手动激活虚拟环境。

```sh
uv sync --dev
uv run python scripts/smoke_current_head_ci_recovery.py
uv run --no-sync python scripts/smoke_rag_import_citation_recovery.py
uv run pytest -q
```

冒烟脚本使用临时资料和独立数据库，不会修改默认知识库；它会启动本地服务并自动清理临时数据。完整的干净环境 CI 恢复步骤见[当前 HEAD 的 CI 恢复验证](#当前-head-的-ci-恢复验证)。

### 启动并完成第一次问答

先导入仓库附带的退款政策样例，再启动网页工作台：

```sh
uv run rag-workbench collection add demo ./examples/docs
uv run rag-workbench serve
```

浏览器会自动打开 `http://127.0.0.1:8000`；若没有打开，可手动访问该地址。选择 `demo` 知识库，在“提出问题”中输入“退款规则是什么？”，提交后查看回答与引用，点击来源核对原文。要保存当前回答，可点击回答下方的“预览 Markdown 答案卡”，检查内容后再点击“下载 Markdown 答案卡”；导出的文件包含问题、回答、引用编号、原文摘录和来源位置。若回答没有引用，答案卡的“原文摘录与出处”部分会显示“本条回答未附原文出处。”，并且不生成引用编号和出处链接。更多导出说明见[预览与下载 Markdown 答案卡](#预览与下载-markdown-答案卡)。运行服务的终端需要保持打开；按 `Ctrl+C` 停止，之后再次执行 `uv run rag-workbench serve` 即可启动，已导入资料仍然保留。

导入命令会创建 `demo` 集合并索引仓库附带的中英文退款政策样例。再次运行会检查文件变化，只重新索引已更改的资料；目录同步还会移除该目录内已删除文件的旧索引，详见[文件夹批量导入](#文件夹批量导入)。`examples/docs/refund-policy.md` 同时包含英文原文和简体中文条款，因此上述中文问题可以检索到退款规则和引用。此样例不代表系统对其他资料提供通用的跨语言检索能力。

也可直接在终端提问，或用启动参数改变网页入口：

```sh
uv run rag-workbench ask "退款规则是什么？" --collection demo --format json
uv run rag-workbench serve --no-browser
uv run rag-workbench serve --host 127.0.0.1 --port 8001 --no-browser
```

后两条是替代启动方式，任选一条运行；使用 `--port 8001` 时访问 `http://127.0.0.1:8001`。

默认数据库为用户主目录下的 `~/.local/share/local-rag/collection.sqlite3`。设置 `LOCAL_RAG_DB` 可指定其他 SQLite 文件，适合隔离工作区；导入和启动服务时需使用同一个设置。例如，macOS / Linux 使用 `export LOCAL_RAG_DB=./demo.sqlite3`，Windows PowerShell 使用 `$env:LOCAL_RAG_DB="./demo.sqlite3"`，然后再执行上面的导入和启动命令。

### 切换资料集与追溯来源

“资料集”和网页中的“知识库空间”是同一个概念。每个资料集独立保存文档，普通搜索和问答只使用当前选中的资料集，不会因没有命中而自动查询其他空间。

1. 在“搜索原文片段”上方的“检索资料集”下拉框中选择资料集，核对下方“当前检索范围”提示。它与页面顶部的“当前知识库空间”同步；从任一入口切换，普通问答和导入目标也会随之更新。
2. 输入关键词并点击“搜索”。先核对结果中的命中文档，再查看原文摘录和位置，例如文本段落或 PDF 页码。需要进一步缩小范围时，在“搜索与问答资料范围”中勾选文档后重新搜索，详见[只在选中文档中检索原文](#只在选中文档中检索原文)。
3. 点击结果卡片中的“打开原文”回看对应位置及上下文；也可点击“查看段落预览”先核对定位片段。提问后的引用同样可以打开原文，核实回答是否有资料依据。
4. 切换到另一资料集后重新搜索或提问。切换会清空旧搜索结果、文档范围选择和当前问答会话，不会删除已导入资料或已保存内容；需要保留当前回答时，先收藏或导出。

结果区的“按来源筛选”只过滤本次已返回的片段，不会切换资料集或重新检索。创建空间、分别导入两组样例并对照引用的完整示例见[按项目建立知识库空间](#按项目建立知识库空间)；自动验证入口见[资料集切换与检索隔离冒烟](#资料集切换与检索隔离冒烟)。

### 冷启动、重启与数据位置

新终端或重启电脑后，先进入仓库根目录，并重新设置之前使用的同一个 `LOCAL_RAG_DB` 路径。需要同步目录时，按需再次执行目录导入命令，然后再运行 `uv run rag-workbench serve` 或 `uv run rag-workbench ask ...`。按 `Ctrl+C` 停止工作台或重启服务不会删除 SQLite 数据；如果改用了另一个数据库路径，工作台会连接到新的空数据库，看起来就像资料丢失，因此导入和查询必须使用相同的路径。

### 连续追问与新建会话

普通单库问答会保留当前页面中的此前问答，后续问题可以承接同一话题。用一份简短的中文资料试用：

```sh
uv run rag-workbench collection add followup-demo examples/answer_export/退款须知.md
uv run rag-workbench serve
```

1. 在网页选择 `followup-demo`，提问“未拆封商品购买后多少天内可以申请退款？”，核对回答引用中的“30 天”。
2. 点击“继续追问”，输入“那退货运费由谁承担？”。工作台会结合此前问答理解当前问题，并从当前知识库重新检索依据；核对引用中的质量问题与其他退货两种运费规则。
3. 查看页面显示的问答轮数，并展开此前问答回看问题和回答。在当前回答旁点击引用，可打开对应原文。
4. 开始新话题时点击“新建会话”。此前问题、答案和引用会从当前会话清除，下一次提问从空白会话开始。

页面可回看当前会话的全部问答，每次追问仅将最近 8 轮作为历史上下文。会话只保存在当前页面内存中。刷新页面或切换知识库会重置会话；改变提问范围时，只清除后续追问使用的历史，已完成回答及其引用仍可查看，进行中的旧范围请求会失效，不会覆盖新范围下的回答。进入知识库对比模式也会清除普通问答的追问历史。需要长期保留的回答请使用[问答收藏](#收藏问答并整理成知识笔记)或[答案卡导出](#预览与下载-markdown-答案卡)。新建会话不会删除已导入资料或已保存笔记。命令行的每次 `ask` 调用独立提问。

此前问答用于理解追问，不能代替当前资料证据。每轮答案仍应以当前范围内的引用原文为准；资料未命中时应查看空结果提示。未配置模型时可使用本地摘录式回答；要获得模型组织的多轮回答，请先[配置模型服务](#配置模型服务)。

检索会同时查询当前问题和带历史的扩展问题，并优先当前问题命中的资料与句子，避免旧话题压过当前问题的新资料。

可运行 `uv run python scripts/smoke_followup_context.py` 验证普通连续追问和会话重置；依赖安装与其他流程见[验证](#验证)。

### 常用命令

下列命令均在仓库根目录执行。将 `资料集名称`、`资料路径` 等替换为自己的值；知识库空间和命令行资料集是同一个概念。

| 用途 | 命令 |
| --- | --- |
| 查看命令帮助 | `uv run rag-workbench --help` |
| 启动工作台 | `uv run rag-workbench serve` |
| 列出知识库 | `uv run rag-workbench collection list` |
| 创建知识库 | `uv run rag-workbench collection create 资料集名称` |
| 导入文件或同步目录 | `uv run rag-workbench collection add 资料集名称 资料路径` |
| 刷新一份已导入资料 | `uv run rag-workbench collection reindex 资料集名称 资料路径` |
| 查看知识库中的文档 | `uv run rag-workbench documents --collection 资料集名称` |
| 提问并显示引用 | `uv run rag-workbench ask "你的问题" --collection 资料集名称` |
| 只在指定资料中提问 | `uv run rag-workbench ask "你的问题" --collection 资料集名称 --source 文件名或路径` |
| 搜索默认知识库 | `uv run rag-workbench search "关键词"` |
| 搜索指定知识库 | `uv run rag-workbench search "关键词" --collection 资料集名称` |
| 只搜索指定资料 | `uv run rag-workbench search "关键词" --collection 资料集名称 --source 文件名或路径` |
| 移除知识库中的一份资料 | `uv run rag-workbench collection remove 资料集名称 资料路径` |
| 重命名知识库 | `uv run rag-workbench collection rename 资料集名称 新名称` |
| 删除知识库 | `uv run rag-workbench collection delete 资料集名称` |

`rag-workbench` 与 `local-rag` 是同一程序的两个入口。若希望在仓库外直接使用 `rag-workbench`，可在仓库根目录执行 `uv tool install .`；本文命令统一使用 `uv run`，便于直接运行当前检出的代码。

### 单份资料重新建立索引

只需导入或更新一份资料时，将文件路径传给 `collection add`。内容变化后再次运行相同命令会重新解析并建立该文件的索引，结果中的 `imported` 会计为 `1`。内容未变时会跳过并报告 `unchanged: 1`。例如：

```sh
uv run rag-workbench collection add demo ./examples/docs/refund-policy.md
```

即使文件内容没有变化，也可强制重新建立这份资料的索引。命令行运行：

```sh
uv run rag-workbench collection reindex demo ./examples/docs/refund-policy.md
```

也可在网页工作台的资料列表中找到对应资料，点击“刷新来源”。刷新会重新读取导入时记录的本地文件路径，并重建该资料的索引。命令行参数可通过 `uv run rag-workbench collection reindex --help` 查看。

可用下面的步骤验证本地文件修改后的刷新与原文预览。

1. 在仓库目录下用文本编辑器新建 `refresh-demo.md`，写入以下内容并保存。

   ```markdown
   # 差旅报销制度

   国内出差住宿报销上限为每人每晚 300 元。
   ```

2. 在仓库根目录按本地路径导入，再启动工作台。若使用 `LOCAL_RAG_DB`，两条命令需使用相同设置。

   ```sh
   uv run rag-workbench collection add refresh-demo ./refresh-demo.md
   uv run rag-workbench serve
   ```

3. 在网页选择 `refresh-demo` 知识库，提问“国内出差住宿报销上限是多少？”。在“文档中的依据”找到 `refresh-demo.md`，点击“查看段落预览”，核对原文中的“300 元”。
4. 保持服务运行，用外部文本编辑器将同一文件中的“300 元”改为“500 元”并保存。在资料列表找到 `refresh-demo.md`，点击该资料的“刷新来源”，等待成功提示。
5. 再次提交相同问题，核对新回答引用中的“500 元”。点击新引用的“查看段落预览”，确认命中段落和来源位置对应更新后的文件。

若导入或重新索引时解析失败，结果会报告错误，已有索引不会先被删除；修复文件后重新运行原命令即可。内容成功更新后，已生成的回答不会自动改写：引用保留回答时的原文摘录，版本化原文链接会在资料变化后提示“原文已更新”。基于旧出处的答案预览和导出会提示出处已过期，请重新提问后再生成；已发布的问答分享仍保留发布时的回答和引用快照。

从网页导入、本地修改到刷新、来源筛选问答、引用导出与失败保留索引的自动验证，见[单份来源刷新的浏览器冒烟](#单份来源刷新的浏览器冒烟)。

### 只在选中文档中检索原文

网页“搜索原文片段”和命令行 `search` 可直接检索已导入资料，无需配置或启动模型服务。在搜索区域的“搜索与问答资料范围”中先选定一份或多份文档，再提交关键词。后端会在排序和截取结果前，将候选文档限定到所选资料。

仓库提供两家虚构组织的差旅住宿制度。两份样例采用相同的适用条件和审核规则，各自规定住宿报销上限。

| 来源文件 | 适用组织 | 住宿报销上限 |
| --- | --- | --- |
| `星桥科技差旅住宿制度.md` | 星桥科技 | 每人每晚 500 元 |
| `云岭制造差旅住宿制度.md` | 云岭制造 | 每人每晚 300 元 |

将两份制度导入同一个知识库，再启动工作台。

```sh
uv run rag-workbench collection create document-scope-demo
uv run rag-workbench collection add document-scope-demo examples/document_scope/星桥科技差旅住宿制度.md
uv run rag-workbench collection add document-scope-demo examples/document_scope/云岭制造差旅住宿制度.md
uv run rag-workbench serve
```

1. 打开网页并选择 `document-scope-demo` 知识库。在“搜索与问答资料范围”输入“星桥”，只勾选 `星桥科技差旅住宿制度.md`，确认当前范围为“仅所选 1 份资料”。在“搜索原文片段”的关键词框输入“国内公务出差住宿报销上限”并搜索，结果和“实际检索范围”应仅包含星桥科技资料，可核对原文中的 500 元。
2. 点击“清除选择（恢复整个知识库）”，再只勾选 `云岭制造差旅住宿制度.md`，搜索同一关键词。此时应仅出现云岭制造的 300 元条款，不应混入星桥科技的 500 元条款。
3. 清空资料名称搜索框，保留当前勾选并再勾选另一份资料，确认范围变为“仅所选 2 份资料”；重新搜索后可在两份资料的并集中对照 500 元和 300 元。资料名称搜索只筛选候选清单，不会自动选中候选项或移除已选文档。
4. 点击“清除选择（恢复整个知识库）”即可恢复当前知识库全部资料，同时清空资料名称筛选，无需逐一勾选所有文档。逐一取消最后一份勾选则进入“仅所选 0 份资料”，此时搜索和普通问答均不能提交，必须重新选择或恢复整个知识库。

更改资料范围会清除旧搜索结果，需重新点击搜索；每次结果下的“实际检索范围”列出本次纳入的资料和命中数量。所选资料内没有匹配片段时，只显示该范围内无命中，不会转查未选资料或其他知识库。这一范围也供普通问答使用，但不限制多知识库比较。

结果区域的“按来源筛选”是另一种操作：它只在**已经返回的片段**中按来源名称显示或隐藏条目，不会重新发起检索，也不能代替检索前的资料范围选择。片段选择与导出方法见[筛选网页检索片段并导出 Markdown](#筛选网页检索片段并导出-markdown)。

命令行用 `--collection` 指定知识库，默认值为 `default`。每个 `--source` 值必须精确且唯一匹配当前知识库中的资料标题、完整路径或文件名。找不到资料或匹配多份资料时，命令会报错。另开一个终端，依次检索全库、一份资料和两份资料。

```sh
uv run rag-workbench search "国内公务出差住宿报销上限" \
  --collection document-scope-demo
uv run rag-workbench search "国内公务出差住宿报销上限" \
  --collection document-scope-demo \
  --source 星桥科技差旅住宿制度.md
uv run rag-workbench search "国内公务出差住宿报销上限" \
  --collection document-scope-demo \
  --source 星桥科技差旅住宿制度.md \
  --source 云岭制造差旅住宿制度.md
```

第一条和第三条命令均返回两份制度及各自的上限，第二条只返回星桥科技的 500 元条款。指定 `--source` 后，输出会先列出所选资料。所选范围内无命中时，命令提示“仅在所选资料中检索，没有匹配的原文片段。”

本机具备 Python 3.10+、uv 和已安装的 Playwright Chromium 后，可直接运行冒烟脚本。脚本会按仓库锁定依赖将当前检出安装到临时环境，通过正式命令导入样例，并验证命令行和网页的全库、单选及多选检索。脚本会另导入一份会议室须知，用于验证所选资料内没有匹配片段的情况。网页流程还检查原文入口和恢复全库检索。

```sh
python3 scripts/smoke_rag_selected_documents.py
```

环境、缓存和独立数据库均位于 `TMPDIR` 指定的临时目录中。运行结束后，脚本会在终端打印截图和日志的保存目录。

### 只在选定资料中提问

普通问答使用搜索区域的“搜索与问答资料范围”，默认使用当前知识库的全部资料；可搜索文档名称或路径并勾选一份或多份资料。已选资料会显示在清单中，数量会同步更新。搜索资料名称只筛选候选清单，不会改变已选范围；取消勾选或点击清单项的“×”即可移除单份资料。导入两份 500 元与 300 元示例资料的步骤见[只在选中文档中检索原文](#只在选中文档中检索原文)。

- **清除选择（恢复整个知识库）**：点击后清空资料名称搜索条件并退出指定资料范围，重新使用当前知识库的全部资料；清除选择不代表进入空选状态，也不需要逐一勾选全部资料。
- **手动取消选择**：逐一取消勾选；取消最后一份资料后进入“仅所选 0 份资料”状态，此时不能提交问题，需重新勾选资料或点击“清除选择（恢复整个知识库）”。
- **实际检索范围**：随每次回答显示本次纳入的资料、命中文档数和片段数。检索、模型使用的原文片段和答案引用均限于所选资料；没有命中时会提示调整问题或选择其他资料，且引用为空，不会自动扩大到整个知识库，也不会混入未选资料。
- **改变范围后追问**：后续问题从新范围重新开始，不再携带旧范围的问答历史。已完成回答仍保留原来的实际范围和引用，便于核对；进行中的旧范围请求会失效。更改尚未提交的选择，不会改写已完成答案的出处。

命令行 `ask` 与 `search` 使用相同的 `--collection`、可重复 `--source` 参数。可分别对相同问题指定不同资料：

```sh
uv run rag-workbench ask "国内公务出差住宿报销上限是多少？" --collection document-scope-demo --source 星桥科技差旅住宿制度.md
uv run rag-workbench ask "国内公务出差住宿报销上限是多少？" --collection document-scope-demo --source 云岭制造差旅住宿制度.md
```

需要模型归纳回答时，先配置可用的模型服务。[配置模型服务](#配置模型服务)

1. 打开工作台，选择 `document-scope-demo` 知识库。在搜索区域的“搜索与问答资料范围”搜索“星桥”，只勾选 `星桥科技差旅住宿制度.md`，然后在“提出问题”中提问“国内公务出差住宿报销上限是多少？”。应从这份资料中核对每人每晚 500 元及其引用。
2. 点击“清除选择（恢复整个知识库）”，再只勾选 `云岭制造差旅住宿制度.md`，提交相同问题。应从这份资料中核对每人每晚 300 元；本次回答和引用不应混入星桥科技资料，上一次回答仍保留原来的范围和出处。
3. 若要同时比较两份资料，可同时勾选它们并提问；回答旁会显示实际检索范围和命中文档数，可逐条检查引用来自哪份制度。
4. 搜索只缩小候选清单，不会自动选中搜索结果。逐一取消所有勾选会进入空选状态并阻止提交；点击“清除选择（恢复整个知识库）”则恢复全部资料。选定范围内没有匹配内容时不会自动扩大到整个知识库。

从资料导入、选择范围到真实模型回答与引用回看的完整验收，见[指定资料问答的端到端验收](#指定资料问答的端到端验收)。仅需检查网页限定资料问答与范围展示时，也可运行 `uv run python scripts/smoke_document_scope.py`；该流程使用独立临时知识库，不会修改默认知识库。

### 从冷启动复现指定来源问答

本流程复用选中文档检索（`07feb60`）、资料集切换与出处回看（`3e12a72`），以及带来源证据的 Markdown 预览和导出（`d7f33e1`）。本次补齐了限定范围无结果时的显式恢复操作，以及从样例导入到范围隔离、原文核对和提交后导出验证的复现步骤；独立冒烟与 CI 产物用于复核实际执行结果。

下面把安装、样例导入、选中资料提问和原文核对放在同一条路径中。先按[快速开始](#快速开始)安装 Git、uv 和 Python，在新终端进入仓库根目录。使用独立数据库，避免与已有资料混淆；导入、提问和启动服务必须使用同一个 `LOCAL_RAG_DB`。

```sh
uv sync --python 3.11 --dev --locked
export LOCAL_RAG_DB="$PWD/source-scope-demo.sqlite3"
uv run --no-sync rag-workbench collection create source-scope-demo
uv run --no-sync rag-workbench collection add source-scope-demo examples/source_scoped_questions/晨星项目上线规则.md
uv run --no-sync rag-workbench collection add source-scope-demo examples/source_scoped_questions/远帆项目上线规则.md
uv run --no-sync rag-workbench collection add source-scope-demo examples/source_scoped_questions/极光项目演练须知.md
uv run --no-sync rag-workbench documents --collection source-scope-demo
uv run --no-sync rag-workbench serve --no-browser
```

Windows PowerShell 在同步依赖后，使用 `$env:LOCAL_RAG_DB="$PWD\source-scope-demo.sqlite3"` 设置同一个数据库位置，再执行其余命令。打开 `http://127.0.0.1:8000` 并选择 `source-scope-demo`。停止服务或重启电脑不会删除已导入资料；新终端需重新设置同一路径再启动服务，无需重复创建资料集。

三份资料均为虚构项目样例，不是实际业务制度。前两份对同一个问题给出不同答案，第三份提供仅在其原文中存在的专门答案：

| 来源文件 | 核对问题 | 预期原文依据 |
| --- | --- | --- |
| `晨星项目上线规则.md` | 上线审批需要提前几个工作日提交？ | 晨星项目至少提前 5 个工作日 |
| `远帆项目上线规则.md` | 上线审批需要提前几个工作日提交？ | 远帆项目至少提前 10 个工作日 |
| `极光项目演练须知.md` | 极光演练的集合口令是什么？ | 松林灯塔 |

1. 在搜索区域的“搜索与问答资料范围”中搜索“晨星”，只勾选 `晨星项目上线规则.md`，再到“提出问题”提交上表中的上线审批问题。核对回答旁的实际检索范围只包含晨星资料，引用中的原文依据为 5 个工作日；点击引用打开原文，确认标题、摘录和位置一致。
2. 点击“清除选择（恢复整个知识库）”，搜索“远帆”并只勾选 `远帆项目上线规则.md`，先不提交新问题。对刚才的回答点击“预览 Markdown 答案卡”和“下载 Markdown 答案卡”。核对预览和下载的文件仍只有原提交范围内的晨星引用、5 个工作日的摘录及原文链接，不会因当前改选远帆而改变。
3. 提交相同问题。新回答的依据应为 10 个工作日，不得借用晨星资料；已完成的旧回答仍保留原来的范围和引用。范围改变后会从新范围开始追问，不延用旧范围的问答历史。
4. 清空资料名称搜索，再同时勾选晨星和远帆资料。提交相同问题，核对两份资料均在实际检索范围内，并从各自引用区分 5 个和 10 个工作日。资料名称搜索只筛候选清单，不会自动增减已选资料。
5. 恢复为只选晨星资料，提问“极光演练的集合口令是什么？”。该范围内应没有匹配依据，引用应为空，不能回答未选资料中的“松林灯塔”。点击无结果提示中的“重新选择资料”可回到资料选择器，原有勾选不变；也可主动点击“清除选择（恢复整个知识库）”。两个操作都不会自动提交问题或搜索，也不会改写这次无结果的实际范围。
6. 用无结果提示中的“清除选择（恢复整个知识库）”恢复全库后，手动再次提交集合口令问题。现在应能从 `极光项目演练须知.md` 核对“松林灯塔”及原文链接。手动取消最后一份勾选是“仅所选 0 份资料”，会阻止提交；它与恢复全库不同。

命令行也可核对相同范围。另开终端并设置同一个 `LOCAL_RAG_DB`，执行：

```sh
uv run --no-sync rag-workbench ask "上线审批需要提前几个工作日提交？" --collection source-scope-demo --source 晨星项目上线规则.md --format json
uv run --no-sync rag-workbench ask "上线审批需要提前几个工作日提交？" --collection source-scope-demo --source 远帆项目上线规则.md --format json
uv run --no-sync rag-workbench ask "极光演练的集合口令是什么？" --collection source-scope-demo --source 晨星项目上线规则.md --format json
uv run --no-sync rag-workbench ask "极光演练的集合口令是什么？" --collection source-scope-demo --format json
```

检查 JSON 中的 `sources`、来源文件、摘录和原文地址；第三条应没有引用，第四条应能追溯到极光资料。这里的选定资料会限制实际检索和模型上下文，与回答后“按来源文件筛选”只过滤已返回引用不同。

未配置模型时，以上步骤验证的是检索范围、摘录证据与引用回看，**不代表模型生成质量已通过**。需要验证模型归纳回答时，先按[配置模型服务](#配置模型服务)准备可用模型，再实际提问并核对其回答和引用；不能把摘录式回答或仅检索的冒烟结果当作真实模型调用通过。自动复现与证据保留方式见[指定来源问答的独立冒烟与证据](#指定来源问答的独立冒烟与证据)。

### 按来源文件筛选回答引用

提交问题前，可用搜索区域的“搜索与问答资料范围”指定要检索的文档。回答出来后，可在“文档中的依据”按来源文件查找已命中的引用。下面沿用[只在选中文档中检索原文](#只在选中文档中检索原文)导入的两份制度，可用本地摘录式回答完成演示。

1. 在问答页选择 `document-scope-demo` 知识库，确认提问资料范围为整个知识库。提问“国内公务出差住宿报销上限是多少？”。
2. 在“按来源文件筛选”搜索框输入 `星桥科技差旅住宿制度.md`。列表会显示该文件的引用，“显示 X / Y 条引用”给出匹配数和引用总数。
3. 点击包含“500 元”的引用卡片，打开原文并定位到星桥科技的住宿报销规定。
4. 在搜索框改为输入 `云岭制造差旅住宿制度.md`，查看该文件包含“300 元”的引用；清空搜索框可恢复全部引用。

引用卡片会显示命中的原文摘录和来源位置。点击卡片可查看出处上下文；引用来自 PDF 时，可在扫描页预览与识别文字之间切换。

可用引用卡片的编号对照当前回答。Markdown 引用清单使用完整回答中的引用。引用资料包收录已勾选的引用。

可运行浏览器脚本复现从导入到打开引用原文的流程。[中文资料导入与引用验证](#中文资料导入与引用验证)

### 复制来源上下文引用

在回答引用卡片中点击“查看段落预览”，打开来源上下文后点击“复制引用”。复制内容只包含当前命中的段落，以及来源标题、位置和来源链接，不会把相邻段落一并放入引用：

```text
<命中文本>

来源：<文档标题>
位置：<位置>
来源链接：<source URL>
```

如果浏览器剪贴板不可用或复制被拒绝，页面会保留完整、可选择的引用文本并提示“请选择文本后复制”。选中文本后可以使用浏览器的复制操作，也可以再次尝试“复制引用”。

来源文件已经更新、删除、无法读取或无法与索引逐段对应时，页面仍会保留索引中的命中段落和上下文供复制，并明确标注“仅为索引快照，非原文”。

安装项目依赖和 Chromium 后，可在仓库根目录运行下面的真实浏览器冒烟命令。脚本通过网页正式导入并索引 `examples/source_passage_preview/` 中两份不含个人资料的中文合成示例，验证检索、上下文展开、实际剪贴板复制、原文定位及关闭弹窗后的状态保留：

```sh
uv run --no-sync playwright install chromium
SOURCE_PASSAGE_PREVIEW_EVIDENCE_DIR=/tmp/source-passage-preview-evidence \
  uv run --no-sync python scripts/smoke_source_passage_preview.py
```

证据目录包含两张截图、实际复制的 `copied-citation.txt`、逐步验收记录、浏览器事件、脱敏后的服务标准输出与错误日志，以及完整异常 traceback（成功时记录无异常）。数据库与运行工作目录不纳入证据；详见 `docs/验收/来源段落预览真实验收.md`。

### 筛选网页检索片段并导出 Markdown

网页“搜索原文片段”用于直接查找已导入资料，不需要先提问。以下导入三份资料到同一知识库并启动工作台：

```sh
uv run rag-workbench collection add snippet-export-demo examples/question_source_filters/差旅报销制度_2024版.md
uv run rag-workbench collection add snippet-export-demo examples/question_source_filters/差旅报销制度_2025版.md
uv run rag-workbench collection add snippet-export-demo examples/question_source_filters/会议室使用须知.md
uv run rag-workbench serve
```

1. 在网页选择 `snippet-export-demo`。在“搜索与问答资料范围”中搜索并勾选 `差旅报销制度_2025版.md`；也可同时勾选 `差旅报销制度_2024版.md`。当前选择会同时用于搜索和普通问答；点击“清除选择（恢复整个知识库）”可恢复全库范围。
2. 在“搜索原文片段”输入“住宿报销上限”并点击“搜索”。“实际检索范围”会显示本次范围；没有命中时，调整资料范围或关键词后重新搜索，系统不会自动搜索范围外的资料。
3. 在结果区“按来源筛选”中输入 `差旅报销制度_2025版.md`，只显示当前搜索结果中该来源的片段。这里的筛选不会重新搜索；改为 `会议室使用须知.md` 时，页面会提示“没有匹配的来源”，清空筛选可恢复当前搜索的全部结果。
4. 勾选要导出的片段，点击“导出所选 Markdown”。浏览器会下载 `搜索片段.md`，其中逐条包含来源、可用位置、文本状态和原文片段。导出只处理当前显示且已勾选的片段。
5. 如果状态栏显示“导出失败”，当前勾选会保留；请求结束后再次点击“导出所选 Markdown”即可重试。重新搜索或更改“搜索与问答资料范围”会清除当前结果和选择，需要重新搜索并勾选片段。

“按来源筛选”只缩小当前网页检索结果列表，导出只包含当前显示且已勾选的片段；两者都不会改变资料索引或问答引用。要在检索前限制搜索和普通问答使用的资料，请调整“搜索与问答资料范围”。更多范围行为见[只在选中文档中检索原文](#只在选中文档中检索原文)。

### 文件夹批量导入

可从命令行同步本地资料目录，也可在网页中一次导入整个资料目录。支持 PDF（`.pdf`）、Markdown（`.md`、`.markdown`）和纯文本（`.txt`），会递归扫描子文件夹。

#### 命令行入口

导入默认资料集：

```sh
uv run rag-workbench import ./examples/docs
```

导入指定资料集（不存在时会自动创建）：

```sh
uv run rag-workbench collection add folder-demo ./examples/docs
```

目录参数会执行同步：新增文件会建立索引，内容变化的文件会更新，未变化的文件会跳过，源目录中已删除的文件会从当前资料集中移除。`imported` 是新增与更新文件数之和，`added`、`updated`、`deleted` 分别统计新增、更新和删除；`unchanged` 统计未变化文件，`removed` 统计实际移除的资料，`errors` 列出包含相对路径与原因的逐文件失败。其余不支持的格式会跳过，单文件解析失败不会阻断其他文件。同步只清理当前资料集中位于指定目录内、且已从源目录删除的资料；不会影响该目录以外的资料或其他资料集。同步由每次命令显式触发，不会持续监控目录。

#### 单文件失败后的修复与重试

同一批次中一个文件解析失败不会阻断其他文件；成功文件会先完成索引并可立即检索。修复失败文件后，无需清空知识库，重新执行同一目录导入即可：内容未变化的成功文件会报告 `unchanged`，修复后的文件会根据此前是否已有成功索引报告 `added` 或 `updated`。例如可用相对路径 `.tmp/recovery-demo` 复现并重试：

```sh
mkdir -p .tmp/recovery-demo
printf '这份资料可以正常检索。\n' > .tmp/recovery-demo/ok.txt
: > .tmp/recovery-demo/broken.txt
uv run rag-workbench collection add recovery-demo .tmp/recovery-demo
printf '修复后的资料内容。\n' > .tmp/recovery-demo/broken.txt
uv run rag-workbench collection add recovery-demo .tmp/recovery-demo
```

#### 网页入口

在资料导入区域选择“文件夹”，可预览后批量导入电脑上的文件夹，或同步工作台所在电脑上的目录。启动工作台后，按以下步骤操作。

```sh
uv run rag-workbench serve
```

1. 在浏览器打开 `http://127.0.0.1:8000`，选择目标知识库空间，也可先新建一个空间。
2. 在“导入类型”中选择“文件夹”，点击“选择本地文件夹”选择电脑上的资料目录（只上传所选文件，不会删除已有索引）。也可填写工作台所在电脑上的目录路径；默认勾选“同步服务器文件夹”，取消勾选则仅导入或更新文件，不移除已删除文件的索引。
3. 选择本地文件夹后会自动预览；填写路径时需点击“扫描文件夹”。检查清单中的相对路径、格式、大小和状态；启用服务器目录同步时，预览还会显示新增、更新、删除和未变文件。
4. 同步时点击“确认并同步”，其余情况点击“确认并建立索引”，等待批量处理完成。结果会逐文件显示成功、跳过或失败；服务器目录同步还会显示新增、更新、删除和未变数量。单个文件解析失败后会继续处理其余文件。
5. 点击“进入知识库问答”，系统会恢复当前知识库的全部资料并清除此前的文件、类型、日期和标签筛选；随后即可围绕新资料提问，并从回答引用打开原文核对。

相同路径且内容未变的已索引资料会跳过，内容发生变化的资料会重新建立索引。不支持的文件格式会列为跳过项目。扫描版 PDF 可使用导入区域的本地 OCR 选项，安装方式见下方“扫描 PDF 与 OCR”。

选择本地文件夹或取消服务器目录同步勾选时均为非删除式导入，不会清理已删除源文件的旧索引。启用服务器目录同步并确认后，才会移除当前知识库中位于该目录范围内、但已从源目录删除的资料，不影响目录范围外的资料或其他知识库。服务器目录同步和命令行同步都由用户显式触发，不会持续监控目录；单文件导入仍是非删除式导入。可按[本地文件夹导入验证](#本地文件夹导入验证)中的临时目录示例检查命令行同步行为。

### 导入 Obsidian 笔记库

启动工作台后，在“Obsidian 导入”区域选择目标知识库空间，并填写本机 Obsidian 笔记库目录路径。先查看预览中的 Markdown 笔记、相对文件夹路径与标签，确认映射后再开始导入。导入结果会列出已处理的笔记；之后可在该知识库中搜索或提问，答案引用可以打开对应笔记原文。

```sh
uv run rag-workbench serve
```

在浏览器打开 `http://127.0.0.1:8000`，选择知识库空间并填写笔记库目录路径，检查文件夹和标签预览后确认导入。初次导入较大的笔记库可能需要一些时间；再次导入时会根据文件变化更新索引。若希望将导入内容保存在独立位置，可在启动前设置 `LOCAL_RAG_DB`，例如：

```sh
LOCAL_RAG_DB=./obsidian-demo.sqlite uv run rag-workbench serve
```

导入完成后，在同一知识库空间搜索笔记中的词语，或提问并点击答案的引用卡片查看原文。原笔记与 SQLite 索引保留在本机；请确保工作台可以访问所选笔记库目录。

## 功能亮点

- 按集合管理文档，导入 PDF、Markdown 和文本，并查看索引进度。
- 选择本地文件夹或填写目录路径，先预览文件清单，再批量建立索引，逐文件查看成功、跳过和失败结果并进入问答。
- 将知识库中的原始资料及标题、来源地址、导入时间等信息导出为 ZIP 资料档案，并可导入到另一知识库继续检索和查看来源。
- 从工作台预览并批量导入 Obsidian Markdown 笔记库，保留文件夹层级与标签；导入后可搜索笔记，并从问答引用打开原文。
- 从当前资料集生成可筛选的资料目录，查看标题、摘要和来源信息，并导出可独立打开的 HTML 文件。
- 通过检索和问答查找资料，按来源文件筛选回答引用；引用卡片显示命中段落预览和来源位置，并可打开原文上下文。PDF 引用可查看扫描页或识别文字。
- 在同一知识库中搜索并勾选本次提问资料，按选定范围实际检索，查看回答旁的范围和命中情况，也可一键恢复整个知识库。
- 从真实问答结果或重新打开的收藏回答预览并生成独立分享页，保留回答、引用摘录、来源位置和可用的原文链接。可打开应用分享链接、打印或保存为 HTML，并撤销应用内的分享链接。
- 阅读原文时可选中一段文字直接提问；回答会显示选中的原文片段，并保留知识库引用和回到原文位置的链接。
- 多选知识库后提交同一个问题，并排查看各库独立检索的回答、原文摘录和可点击的引用位置。
- 在原文中选中文字添加个人批注，随时编辑、删除和搜索，或从问答来源卡片与批注列表返回对应原文。
- 在网页问答卡片中预览并下载 Markdown 答案卡，或下载 Word 文档；Markdown 保留问题、回答、引用来源、原文摘录和返回出处位置的链接。
- 从当前回答预览并下载 Markdown 引用清单，整理该回答中的引用条目；清单与包含完整问答的答案卡、按勾选来源导出的引用资料包用途不同。
- 在回答页勾选有用引用并导出 Markdown 资料包，按选择收录回答、来源标题、原文片段及回到原文的位置链接。
- 收藏重要问答，并从知识库首页重新打开完整回答和来源引用；取消收藏不会删除原对话。
- 将问答连同原问题、原回答、引用来源、知识库和收藏时间保存为知识笔记；可按标题或关键词搜索、重新打开回答、跳回引用原文、编辑主题或删除笔记。
- 在问答结果中选择要保留的引用片段，编辑笔记标题并保存问题、回答及原文定位；可在“引用笔记”中搜索、回看、跳转来源并导出 Markdown。
- 从选定资料整理可编辑术语表，保留别名、释义、原文摘句和来源位置，支持搜索、合并、来源跳转及 Markdown／CSV 导出。
- 将满意的问答加入可编辑的常见问题手册，保留回答时的原文摘录和来源位置，并导出 Markdown 或可离线阅读的单文件 HTML。
- 对照同一资料集中的 2–4 份方案，按自定义维度生成可保存、可编辑的比较表。单元格区分原文支持、仅检索依据、未找到和个人补充；支持跳回原文、重新打开，以及导出带来源编号的 Markdown 和 CSV。
- 对 CSV 和 Excel 工作簿筛选记录并执行计数、求和、平均值和分组汇总，结果链接到源行和单元格。
- 从所选文档或问答引用生成可编辑、带原文出处的学习卡片，逐张自测并筛选待复习卡片，也可从问题清单生成可导出的 FAQ 与批量答案。
- 为扫描 PDF 使用本地 Tesseract OCR，并在引用中查看识别文本和页面位置。

## 原文批注

启动工作台并导入 PDF、Markdown 或纯文本资料后，打开资料列表中该资料的来源。阅读器会显示引用原文，可在其中选中文字并点击“批注选中文字”，填写说明后保存。打开已有批注可以编辑或删除。

从工作台导航进入“我的批注”，可搜索批注文字或原文摘录，并按资料筛选。点击批注下方的原文入口会打开阅读器并标出对应文字。提出问题后，相关批注也会显示在问答来源卡片中，点击即可回看原文位置。

批注和资料索引保存在工作台使用的本地 SQLite 数据库中，刷新页面或重启后仍可读取。数据库默认位于 `~/.local/share/local-rag/`，设置 `LOCAL_RAG_DB` 可指定其他数据库文件。删除资料时，其批注也会一并删除。更新资料后若无法唯一找回原文选区，批注仍会保留，但暂时无法跳转定位。

可用真实浏览器运行以下精简冒烟流程。它会启动工作台并导入仓库内的退款政策样例，验证新增、编辑、删除、搜索、资料筛选、问答来源回看，以及重启后的批注读取和原文定位。首次运行前安装开发依赖和 Chromium。

```sh
uv sync
uv run playwright install chromium
uv run python scripts/smoke_source_annotations.py
```

## 阅读原文时针对选段提问

阅读 PDF、Markdown 或纯文本资料时，可以直接围绕当前段落提问，不必把原文复制到聊天框。先导入仓库中的退款须知示例并启动工作台：

```sh
uv run rag-workbench collection add reading-demo examples/answer_export/退款须知.md
uv run rag-workbench serve
```

打开 `http://127.0.0.1:8000`，切换到 `reading-demo`，搜索“退货运费”，再打开结果中的原文。选中“因质量问题退货，由商家承担退货运费；其他退货由购买人承担运费。”，点击阅读器里的“针对选中内容提问”，填写“因质量问题退货时，谁承担运费？”并提交。

回答会同时参考选中片段、当前文档上下文和检索到的相关资料，并在答案旁保留本次选中的原文、文档位置及可点击的来源引用。点击“继续追问”可围绕同一段原文继续提问；点击“返回原文选区”会重新打开原文并标出刚才读到的位置。PDF 可在阅读器的识别文字区域选择文字，返回时会定位到对应 PDF 页。未配置模型服务时仍可使用本地检索结果生成摘录式回答；如需模型完整归纳，请按[配置模型服务](#配置模型服务)设置可用模型。

## 保存式方案比较

比较表直接使用当前资料集中的资料、检索和来源定位。先创建资料集并导入要比较的方案；以下命令逐份导入样例目录中的三份产品资料，不会把验收记录作为产品方案导入：

```sh
uv run rag-workbench collection create plans
uv run rag-workbench collection add plans examples/comparison_matrices/澄海检索.md
uv run rag-workbench collection add plans examples/comparison_matrices/松竹协同.md
uv run rag-workbench collection add plans examples/comparison_matrices/星舟知识库.md
uv run rag-workbench serve
```

打开 `http://127.0.0.1:8000`，切换到 `plans` 资料集，在“资料对照”区选择 2–4 份资料，填写比较问题，再添加、修改或删除比较维度，例如“采购价格（人民币）”“部署方式”和“服务期限”。最多可设置 12 个维度，每个维度不超过 100 个字符。开启“使用当前已配置模型生成对照结论”后，工作台会沿用已有检索流程为每份资料、每个维度查找依据，并调用已配置模型组织结论；未开启时只显示检索到的原文依据。按[配置模型服务](#配置模型服务)设置可用模型。若模型服务未配置或不可用，使用检索模式仍可查看来源，但不能据此验收模型生成。

生成的比较表会自动保存在当前资料集，可从“已保存的比较表”再次打开。编辑单元格后点击“保存此格”即可保留修改；保存空白单元格会恢复生成时的内容。状态含义如下：

- **来源支持**：模型生成的结论关联了可核对的原文片段。
- **仅检索依据**：显示检索到的原文，没有生成式模型的归纳。
- **未找到**：没有找到可引用的原文依据。这表示资料中未检索到支持信息，不代表现实中一定不存在该信息，也不能视为方案承诺。
- **个人补充**：用户手动填写的内容，不带原文支持标记。若格内仍列有生成时的原文，它只是编辑前的参考依据，不能证明个人补充正确。

点击单元格下方的依据卡片可以打开对应资料位置，核对原文摘录。导出的 Markdown 为来源加上 `[1]` 等编号，并附来源位置、原文片段和可点击链接；CSV 将单元格内容、状态和来源编号与原文位置、片段及链接一并列出。没有来源的“未找到”和“个人补充”不会获得虚假的来源编号。

`examples/comparison_matrices/` 中的三份原创产品方案都给出价格与部署方式，均没有提供服务期限；其中出现的“每年”只描述价格计费周期，不能推断为合同或服务期限。运行 `uv run python scripts/smoke_comparison_matrices.py` 可通过真实浏览器工作台导入样例、生成比较表、核对引用跳转、编辑并重新打开单元格，再下载并检查 Markdown 与 CSV。冒烟脚本会逐字节比对浏览器下载与导出 API 响应，并检查真实响应头中的附件文件名。该流程使用当前配置的模型；若尚无可用模型，可用 `uv run python scripts/smoke_comparison_matrices.py --retrieval-only` 单独验证检索、保存、出处和导出，但此模式不验收模型生成。浏览器验收记录见 [`examples/comparison_matrices/冒烟记录.md`](examples/comparison_matrices/冒烟记录.md)。

CI 还运行 `uv run --no-sync python scripts/smoke_comparison_ci_recovery.py`，使用两份隔离的临时资料和独立数据库，通过真实浏览器验收导入、比较表显示、两份资料的来源定位，以及 Markdown／CSV 下载内容与比较表及导出 API 的一致性。在已安装项目依赖的 Python 环境中，也可直接执行 `python3 scripts/smoke_comparison_ci_recovery.py`。验收诊断、完整异常堆栈、服务日志、下载文件和网页截图保留在脚本输出的临时目录中，CI 会上传这些产物。

本次恢复对应的失败运行为 `50192050427`，`head_sha` 为 `31972c2cc7672a2c841dfcb0e948c082015ee093`。公开 job 页面显示第 17 步 `uv run --no-sync python scripts/smoke_comparison_ci_recovery.py` 以退出码 1 失败。本次访问未取得官方步骤日志，日志地址返回 404，匿名 Actions API 返回请求限额错误，官方失败根因仍待日志确认。[查看失败运行](https://github.com/zhyzx35607/local-rag-workbench/actions/runs/50192050427)

在 Python 3.11 隔离环境中原样运行该失败提交的冒烟脚本，本地退出码为 1，异常为 `Event loop is closed! Is Playwright already stopped?`。当次导入、比较、来源和导出请求均已成功，异常发生在 `sync_playwright()` 退出后关闭浏览器上下文的清理阶段。恢复分支已调整清理顺序，并保留对应回归测试。此前本地冒烟中的 `ModuleNotFoundError: No module named 'pypdf'` 则发生在依赖安装不完整的启动尝试中，可由该次 `serve.log` 和 `diagnostics.json` 核对。

如果只需不保存编辑的一次性对照结果，可使用下方的 `compare-sources` 命令行功能。

命令行 `compare-sources` 仍适合一次性生成不需保存编辑的对照结果。先导入资料并查看编号：

```sh
uv run rag-workbench collection add plans ./examples/source_compare
uv run rag-workbench documents --collection plans
```

随后将资料编号作为重复的 `--document` 参数传入，并可重复指定比较维度：

```sh
uv run rag-workbench compare-sources --collection plans \
  --document DOCUMENT_ID_1 --document DOCUMENT_ID_2 \
  --question "这些方案的费用和限制有什么不同？" \
  --dimension 费用 --dimension 使用限制 \
  --markdown plan-comparison.md
```

`examples/source_compare/` 提供两份原创方案资料，可用于验证一次性 CLI 对照。运行 `uv run python scripts/smoke_source_compare.py` 会检查导入、检索、对照和 Markdown 导出。脚本使用当前配置的模型服务；如果没有可用模型，会明确报告模型验收未完成，并继续检查本地检索和导出链路。

## 文档版本比较

在资料列表选择“比较文档版本”，为两份文档分别设为旧版和新版，再选择“查看章节改动”。比较页按章节并列显示两版原文，将新增、删除和修改的文本标出来；点击章节或变化片段可回到对应来源。可切换“只看变化”和全文，并下载包含文档名称、章节、变更片段及来源位置的 Markdown 清单。结果只反映提取到的文本差异，不推断业务含义，也不把 PDF 版式变化当作业务变化。支持 Markdown、纯文本和 PDF；扫描 PDF 的文字识别方式见[扫描 PDF 与 OCR](#扫描-pdf-与-ocr)。

可以用仓库中的原创产品说明体验新增章节、删除条款和局部文字修改。先将样例目录导入资料集，再启动工作台：

```sh
uv run rag-workbench collection add version-demo ./examples/document_compare
uv run rag-workbench serve
```

在 `http://127.0.0.1:8000` 选择 `version-demo`，点击“比较文档版本”，将“青禾设备巡检平台产品说明_1.2.md”设为旧版，将“青禾设备巡检平台产品说明_1.3.md”设为新版，然后选择“查看章节改动”。核对新增的“移动端提醒”、删除的“人工巡检表归档”和修改后的告警通知，点击变化两侧的来源链接查看原文，再下载 Markdown 清单。把 1.3 同时设为旧版和新版再次比较，应显示没有文本变化。也可运行 `uv run python scripts/smoke_document_compare.py`，通过真实本地 Web 服务自动核对导入、章节结果、来源链接和 Markdown 内容。

## 导出资料目录

资料目录会收录当前知识库空间中的全部资料，显示标题、摘要和来源信息。先导入仓库附带的示例资料并启动工作台：

```sh
uv run rag-workbench collection add catalog-demo ./examples/docs
uv run rag-workbench serve
```

打开 `http://127.0.0.1:8000` 并切换到 `catalog-demo`。在资料列表中输入标题关键词即可筛选资料，点击来源链接可在工作台查看对应原文。点击“导出资料目录”会下载当前空间的独立 HTML 文件，其中包含各资料的标题、摘要、来源文件名和原文位置。

导出的 HTML 可直接用浏览器离线打开，标题筛选及已保存的摘要和来源信息无需启动工作台。来源链接指向导出时的工作台地址，只有该地址可访问时才能打开原文。运行 `uv run python scripts/smoke_library_catalog.py` 可用仓库示例资料实测空间切换、标题筛选、来源查看、HTML 下载，以及停止工作台后的离线打开和筛选。

## 导出离线知识库包

离线知识库包把一个资料集整理成可直接分享的静态阅读站点。包内包含文档目录、文档全文、中文全文搜索、原文段落或 PDF 页码定位，以及已经保存的问答和引用摘录。导出完成后不需要再次上传资料，也不需要启动 RAG 服务。解压后打开 `index.html` 即可浏览和搜索。原文链接会优先指向包内文件，导出记录中无法离线访问的外部链接会标注为“需要联网”。

先准备一个包含 PDF、Markdown 和已保存问答的资料集。网页工作台中切换到目标资料集，在“离线知识库包”卡片点击“预览”，确认文档目录、问答和引用均已显示，再点击“导出离线包”。导出完成后点击“下载”，保存 `.zip` 文件。预览使用与导出相同的数据，可在下载前检查文件数量和外部链接提示。

也可以通过命令行导出。`--out` 指定静态站点目录，`--archive` 指定可分享的 ZIP 文件路径。使用 `--preview` 可以只查看将要打包的文档和问答：

```sh
uv run rag-workbench offline-bundle export \
  --collection answer-demo \
  --out build/answer-demo-offline \
  --archive build/answer-demo-offline.zip
```

导出前可先查看预览数据：

```sh
uv run rag-workbench offline-bundle export --collection answer-demo --preview
```

需要单独查看静态站点时解压压缩包，并直接打开入口文件：

```sh
unzip build/answer-demo-offline.zip -d build/answer-demo-offline
open build/answer-demo-offline/index.html       # macOS
# xdg-open build/answer-demo-offline/index.html # Linux
```

站点顶部的搜索框支持中文关键词，结果会显示文档标题、命中文本和页码或段落位置。点击结果中的“查看原文”可在包内阅读器打开对应位置。问答区保留保存时的问题、回答、引用页码或段落和原文链接。链接旁的“需要联网”提示表示目标只存在于导出时的工作台或外部网站，离线状态下无法打开，但引用摘录仍可阅读。

使用仓库的真实样例可以验证完整流程。该流程导入 PDF、Markdown，保存一条问答，导出 ZIP，关闭工作台后在浏览器中打开 `index.html`，并检查中文搜索、文档定位、引用展示和压缩包内容：

```sh
uv run python scripts/smoke_offline_knowledge_bundle.py
```

冒烟脚本会在临时数据库和目录中运行，不会修改默认资料集。若要手动验收，先运行 `uv run rag-workbench serve --no-browser`，完成网页导出后停止该进程，再使用浏览器的离线模式打开解压后的入口文件。分享压缩包时请一并保留其中的 `index.html`、`assets/`、`documents/` 和 `data/` 文件，直接压缩导出目录即可。

## 导出和导入知识库资料档案

资料档案将一个知识库的原始资料和来源信息打包为 ZIP，适合长期备份或迁移到另一台机器。导入时会把原文件加入所选知识库并重新建立检索索引，保留文档标题、来源地址和原始导入时间。

先用仓库附带的真实退款资料准备一个知识库并启动工作台。

```sh
uv run rag-workbench collection add archive-source examples/answer_export/退款须知.md
uv run rag-workbench serve
```

1. 在浏览器打开 `http://127.0.0.1:8000`，将“当前知识库空间”切换到 `archive-source`。在文档列表上方的“资料档案（ZIP）”区域点击“导出资料档案”，保存下载的 ZIP。
2. 在当前或另一台机器启动工作台，在“新建知识库空间”中输入 `archive-restored` 并点击“创建”，确认当前空间为 `archive-restored`。也可以选择已有知识库接收资料。
3. 点击“选择 ZIP 档案”，选择刚下载的文件，再点击“导入资料档案”。完成提示出现后，在文档列表中确认“退款须知.md”已恢复。
4. 在“搜索原文片段”中搜索“未拆封商品自购买之日起”，打开命中结果的来源链接，核对“未拆封商品自购买之日起 30 天内可申请退款”的原文。文档列表中的来源链接也可用于继续阅读。

ZIP 内的 `documents/` 保存原文件，`manifest.json` 是 UTF-8 可读清单，记录知识库名称、导出时间，以及每份文档的文件名、标题、格式、来源地址、导入时间、修改时间和附加元数据。可解压查看原资料和清单，也可将完整 ZIP 复制到另一台设备后导入。导入后生成的来源链接指向目标工作台中的原文位置。

CSV、XLSX 原表格也会一起迁移，导入后可在“表格”页面选择工作表、浏览数据并打开来源行。已完成转录的音频会连同原录音、转录文字和时间位置一起迁移，导入后可搜索转录内容，从命中结果的来源链接打开音频阅读页，定位并播放对应片段。

可运行以下精简验收，无需配置模型服务或安装浏览器。脚本在临时目录中隔离保存数据库、资料和档案，通过真实 HTTP 服务核对导出档案仅包含选定资料集的资料，检查原文件和来源信息恢复，以及恢复后的问答内容和引用。问答检索使用本地流程，结束后自动清理临时存储。

```sh
uv run python scripts/smoke_collection_archive.py
```

首次运行浏览器冒烟脚本前，先安装 Chromium。

```sh
uv run playwright install chromium
```

运行以下脚本可启动真实应用，导出样例文档和表格、导入新知识库，并检查检索、来源定位及原始文件和元数据恢复。

```sh
uv run python scripts/smoke_knowledge_archive.py
```

## 导出和导入所选资料

需要在工作区之间传输部分资料时，进入“文档工作台”，勾选要迁移的文档，在“所选资料传输（ZIP）”区域点击“导出所选资料”下载 ZIP。打开另一工作区并选择目标知识库，在同名区域点击“选择 ZIP 档案”，选择下载的文件，再点击“导入到当前空间”。导入成功后会显示原资料集、目标空间及资料来源明细。导入会恢复文档标题、原文件和来源元数据，资料可在目标知识库中参与问答，并可从答案引用打开原文。

此功能只传输勾选的资料；与上方的知识库资料档案不同，资料档案用于导出和导入整个知识库。

## 文档问答与检索

命令行可以对默认集合导入、检索和提问：

```sh
uv run local-rag import ./samples/field-notes.md
uv run local-rag search "饮水点在哪里？"
uv run local-rag ask "饮水点在哪里？"
```

提问时可按文件名、扩展名和文件修改日期缩小检索范围：

```sh
uv run rag-workbench ask "退款规则是什么？" --collection demo --file refund-policy.md --type md --after 2025-01-01 --before 2025-12-31 --format json
```

## 文档标签与限定问答

同一知识库中的资料可以使用自定义标签分类，例如“合同”“产品”或“会议”，无需为每个主题另建知识库。标签保存在本机数据库中，刷新工作台或重启后仍会保留。

先导入要整理的资料并启动工作台：

```sh
uv run rag-workbench collection create tag-demo
uv run rag-workbench collection add tag-demo examples/docs/refund-policy.md
uv run rag-workbench collection add tag-demo examples/comparison_matrices/澄海检索.md
uv run rag-workbench collection add tag-demo examples/comparison_matrices/星舟知识库.md
uv run rag-workbench serve
```

在浏览器切换到 `tag-demo`，在文档列表中为每份资料输入一个或多个标签并点击“添加”；已有标签旁的“×”可删除单个标签。批量整理时，勾选多份资料，在“批量覆盖标签”中输入以逗号分隔的标签，再点“应用到选中资料”。批量操作会用输入的标签整体替换所选资料当前的标签。

提问前，在“筛选证据”的“文档标签（可多选）”中选择一个或多个标签。选择“合同”后，检索范围仅包含带有“合同”标签的资料；同时选择“合同”和“产品”时，任一标签匹配的资料都可参与检索。未选择标签时不按标签限制。当前检索结果及回答引用只会来自筛选命中的资料；清除标签选择即可恢复在整个知识库中检索。此筛选用于当前知识库的普通问答，知识库对比模式不显示文档标签筛选。

### 导出引用资料包

在回答页勾选要分享或归档的引用，再点击“导出引用资料包”。下载的 Markdown 文件包含当前问题和回答、所选来源标题、检索到的原文片段，以及返回知识库原文位置的链接。链接会打开导出时工作台中的对应资料位置；查看完整原文时，工作台和资料需要可访问。

可用仓库附带的[退款须知](examples/answer_export/退款须知.md)体验。启动工作台并导入样例：

```sh
uv run rag-workbench collection add answer-demo examples/answer_export/退款须知.md
uv run rag-workbench serve
```

打开 `http://127.0.0.1:8000`，切换到 `answer-demo`，提问“未拆封商品购买后多少天内可以申请退款？”，勾选回答中的引用并导出资料包。打开下载的 `.md` 文件，核对回答、来源标题、原文定位和“未拆封商品自购买之日起 30 天内可申请退款”的原文片段。未配置模型时，工作台也可直接使用检索到的原文完成验证。运行 `uv run python scripts/smoke_source_pack.py` 可通过真实浏览器自动导入样例、提问、选择引用并核对导出文件及出处链接。

### 预览与下载 Markdown 答案卡

在浏览器工作台选择资料集并提出问题后，可点击回答下方的“预览 Markdown 答案卡”查看将要导出的 Markdown 文本，再点击“下载 Markdown 答案卡”保存 `.md` 文件。预览和下载都使用页面上当前显示的回答及引用，不会重新提问；切换空间后，旧回答及其操作入口会清除。

答案卡默认下载为 `answer-note.md`，注明知识库空间，并保留问题、回答、引用编号、原文摘录、来源名称与位置。回答中的引用编号和出处条目均链接到同一知识库中的对应原文位置；PDF 引用定位到对应页。下载后的文字和摘录可离线阅读，但打开出处链接需要导出时的工作台地址及对应资料仍可访问。分享本机地址导出的文件时，接收者可阅读摘录；要查看完整原文，接收者也需要能连接到该工作台。

可用仓库附带的[退款须知](examples/answer_export/退款须知.md)体验完整流程：

```sh
uv run rag-workbench collection add answer-demo examples/answer_export/退款须知.md
uv run rag-workbench serve
```

打开 `http://127.0.0.1:8000`，切换到 `answer-demo`，提问“未拆封商品购买后多少天内可以申请退款？”。先点击“预览 Markdown 答案卡”，核对问题、回答和出处，再点击“下载 Markdown 答案卡”。用文本编辑器或 Markdown 阅读器打开下载的 `.md` 文件，检查空间名称、引用编号、来源名称与位置，并确认原文摘录中有“未拆封商品自购买之日起 30 天内可申请退款”。未配置模型时，工作台会摘录检索到的原文，也可完成这个流程。

运行真实浏览器端到端冒烟，自动创建独立资料空间、导入样例、完成检索问答、预览并下载答案卡，核对引用片段和来源路径，并验证文件可在服务重启后读取：

```sh
uv run python scripts/smoke_answer_card_export.py
```

脚本使用本地示例资料和真实网页入口，不依赖模型服务；会核对答案、原文摘录与来源位置，并在重启本地服务后重新读取导出的 Markdown 文件。运行结果和临时数据库保存在 `$TMPDIR` 下，测试服务会在结束后自动停止。CI 中的兼容冒烟还会验证出处跳转与切换空间时清除旧回答，可直接运行：

```sh
uv run python scripts/smoke-answer-export.py
```

没有引用来源的回答也可预览并下载答案卡；“原文摘录与出处”部分会显示“本条回答未附原文出处。”，不会生成引用编号或出处链接。针对带引用答案卡的预览和下载，可运行：

```sh
uv run python scripts/smoke_cited_answer_export.py
```

该脚本会验证带引用答案卡的预览、下载及出处位置，并额外检查无可用引用时的提示和导出内容。

静态格式示例覆盖[单来源](examples/cited_answer_export/单来源.md)、[多来源](examples/cited_answer_export/多来源.md)和[无可用引用](examples/cited_answer_export/无可用引用.md)三种答案卡；内容为虚构脱敏占位，并非实际检索或导出记录。

### 预览与下载 Markdown 引用清单

在网页工作台完成问答后，点击当前回答旁的“预览引用清单”查看这次答案中的引用条目，再点击“下载 Markdown 引用清单”保存 `.md` 文件。预览和下载都使用页面上当前显示的答案及其引用，不会重新提问或检索，也无需勾选引用。清单按当前回答列出引用来源、原文位置和摘录（有可用链接时也会保留链接），不包含完整问题和回答正文；需要连同问答一起保存时使用上面的[Markdown 答案卡](#预览与下载-markdown-答案卡)，需要只打包手动选中的引用及其原文摘录时使用[引用资料包](#导出所选引用资料包)。

可使用退款须知样例体验：启动工作台并切换到 `answer-demo`，提问“未拆封商品购买后多少天内可以申请退款？”，先预览引用清单并核对引用条目，再下载 Markdown 文件并打开检查。无需配置模型服务，也可用检索到的原文完成流程。运行真实浏览器冒烟验证此流程：

```sh
uv run python scripts/smoke_citations_export.py
```

### 生成带引用的回答分享页

在网页工作台完成问答后，可从回答详情点击“预览分享页”，核对将要分享的问题、回答、引用摘录、来源位置和原文链接，再点击“生成分享页”。也可以在知识库首页打开收藏回答，或进入导航中的“问答收藏”（页面标题为“问答笔记”）点击“打开回答”，再生成分享页。生成的页面保存这次回答及引用的快照。点击“打开分享页”可在工作台查看，点击“保存 HTML”可保存包含完整回答和引用的独立 HTML 文件。分享页内同样提供“保存 HTML”，点击“打印 / 保存 PDF”可使用浏览器打印或另存为 PDF。

可用仓库附带的退款须知验证完整流程：

```sh
uv run rag-workbench collection add answer-share-demo examples/answer_export/退款须知.md
uv run rag-workbench serve
```

在浏览器打开 `http://127.0.0.1:8000`，切换到 `answer-share-demo`，提问“未拆封商品购买后多少天内可以申请退款？”。点击回答详情中的“预览分享页”并确认引用与定位，再生成分享页，打开链接并保存 HTML。HTML 可以在浏览器中独立打开，打印页面时也可另存为 PDF。

分享页会保留可用的段落、页码或页面区域定位。来源地址不可用时仍可阅读引用摘录和位置说明。使用工作台分享链接时，接收者需要能访问生成链接所用的工作台地址。同一局域网的同事需通过该电脑可访问的局域网地址打开工作台。可用 `uv run rag-workbench serve --host 0.0.0.0 --port 8000` 监听局域网接口，再从工作台的局域网地址生成分享页。打开引用原文还需要工作台及对应资料可访问。下载的 HTML 可以独立打开并阅读，撤销分享页只会使工作台上的分享链接失效，不会删除已经下载的 HTML。

运行分享页冒烟脚本，可通过真实浏览器导入样例、提问、预览并生成分享页，检查回答和引用原文链接，再保存 HTML 并撤销分享页。

```sh
uv run playwright install chromium
uv run python scripts/smoke_answer_share.py
```

### 导出所选引用资料包

回答页会为每条引用提供选择框。勾选需要分享或归档的来源后，点击“导出引用资料包”，即可下载 Markdown 文件。资料包保留当前问题和回答，并仅收录所选引用的来源标题、检索到的原文片段、段落或页码定位及原文链接；导出使用页面上已经显示的回答和引用，不会重新提问或扩大检索范围。未选择引用时，先勾选至少一条再导出。

可使用退款须知样例导入实际文档并体验：

```sh
uv run rag-workbench collection add source-pack-demo examples/answer_export/退款须知.md
uv run rag-workbench serve
```

在浏览器打开 `http://127.0.0.1:8000`，切换到 `source-pack-demo`，提问“未拆封商品购买后多少天内可以申请退款？”。检查答案中的引用摘录，勾选需要的引用并导出资料包；打开下载的 `.md` 文件，核对答案、来源标题、摘录和定位链接。链接指向导出时的工作台和原始资料，离线时仍可阅读包内文本，但访问完整原文需要工作台和资料可用。

### 下载回答 Word 文档

浏览器工作台完成一次问答后，点击回答旁的“下载 Word 文档”，即可下载可继续编辑的 `.docx` 文件。文档保留这次的问题和回答，并将引用来源按条目清晰列出；引用编号、来源名称、原文位置和可点击的出处链接可用于回到工作台核对原文。中文标题、回答中的列表以及多条引用会按 Word 文档结构排版。导出使用页面上已经显示的回答，不会重新提问。

可继续使用上面的 `answer-demo` 示例完成问答并下载。用 Word、LibreOffice 或其他兼容软件打开文件，核对问题、回答以及各条引用；点击出处链接可以回到对应资料位置。链接指向导出时的工作台，因此查看完整原文时，工作台和对应资料仍需可访问。运行 `uv run pytest -q tests/test_answer_docx_export.py` 可检查 DOCX 内容结构和网页下载响应；完整检查由 `uv run pytest -q` 执行。

要通过真实浏览器完成导入、提问、下载并检查 Word 文档，可运行：

```sh
uv run python scripts/smoke-answer-doc-export.py
```

如尚未安装 Playwright 浏览器，先运行 `uv run playwright install chromium`。下载文件和验收记录保存在 `.tmp/answer-doc-export-smoke/`。

### 命令行 Markdown 答案导出

命令行可将 `ask --format json` 保存的问答结果导出为带引用的 Markdown，保留回答、原文摘录和 JSON 中的出处路径。默认导出第 1 条答案；会话包含多条答案时，可用 `--answer` 指定答案序号，序号从 1 开始。省略 `--out` 时，Markdown 会写入标准输出，可在终端查看或用 `>` 重定向到文件。

```sh
uv run rag-workbench ask "未拆封商品购买后多少天内可以申请退款？" --collection answer-demo --format json > answer.json
uv run rag-workbench answer-export answer.json --out answer.md
```

例如，`uv run rag-workbench answer-export answer.json --answer 2 --out answer-2.md` 会导出第 2 条答案；`uv run rag-workbench answer-export answer.json > answer.md` 会将默认的第 1 条答案写入 `answer.md`。从网页回答页预览或下载[Markdown 答案卡](#预览与下载-markdown-答案卡)时，出处链接会使用工作台地址并指向对应知识库空间。

### 收藏问答并快速回看

在浏览器工作台切换到目标知识库并提出问题后，可直接在回答结果中收藏或取消收藏。知识库首页的收藏区会列出已收藏的问答；打开收藏项可查看完整回答和引用，点击引用可跳转到对应文档位置。

取消收藏后，收藏区不再显示该条目，原对话和当前回答仍可在原处查看。需要编辑主题、添加个人笔记或导出 Markdown 时，可将回答“收藏为笔记”，再前往导航中的“问答收藏”整理；页面标题为“问答笔记”。

可使用仓库附带的[退款须知](examples/answer_export/退款须知.md)体验：

```sh
uv run rag-workbench collection add chat-pins-demo examples/answer_export/退款须知.md
uv run rag-workbench serve
```

打开 `http://127.0.0.1:8000`，切换到 `chat-pins-demo`，提问“未拆封商品购买后多少天内可以申请退款？”，收藏回答。回到知识库首页收藏区打开该问答，查看完整回答并点击引用核对原文位置；再取消收藏，确认原对话仍可查看。

使用已有的非空本地知识库运行真实浏览器冒烟流程，验证提问、收藏、回看来源及取消收藏。脚本会只读打开原数据库并在临时副本上运行，不会导入示例资料或改动原库；可指定数据库路径和知识库名称：

```sh
uv run playwright install chromium
uv run python scripts/smoke_chat_pins.py --db /path/to/collection.sqlite3 --collection existing-collection
```

省略 `--db` 时使用工作台默认数据库，省略 `--collection` 时使用 `default`。脚本从所选知识库的首条原文生成检索问题，也可通过 `--question` 指定问题。若知识库没有可检索文档和段落，脚本会在启动浏览器前停止；此时需要换用已有的非空知识库再验证。

### 收藏问答并整理成知识笔记

在浏览器工作台切换到目标知识库并提出问题，核对回答和出处后，点击回答结果中的“收藏为笔记”。工作台会立即保存当时的原问题、原回答、引用摘录和来源位置，并记录知识库与收藏时间，无需重新提问即可回看。问题本身就是笔记标题。

打开导航中的“问答收藏”（页面标题为“问答笔记”），查看当前知识库的收藏。搜索会匹配问题标题、回答、主题、个人笔记及引用来源；用空格分开多个关键词时，结果须同时包含这些关键词，也可按主题筛选。点击笔记卡片的“打开回答”可阅读完整回答和引用，点击“原文引用”中的来源链接会在新标签回到对应知识库的原文段落或 PDF 页码。

笔记页面地址会保留当前知识库、搜索词、主题筛选和已打开的回答。刷新页面、重新打开该地址或使用浏览器后退时，会恢复对应的筛选结果和展开的回答。

点击笔记详情的“编辑”可填写主题和个人笔记，再点击“保存修改”。“导出 Markdown”会保留问题、回答、收藏信息、个人笔记和来源链接。点击“删除”即可移除不再需要的笔记。

可使用退款须知样例完成完整流程。先为本次体验指定数据库，再导入资料并启动工作台：

```sh
export LOCAL_RAG_DB=./bookmark-demo.sqlite3
uv run rag-workbench collection add bookmark-demo examples/answer_export/退款须知.md
uv run rag-workbench serve
```

打开 `http://127.0.0.1:8000`，切换到 `bookmark-demo`，提问“未拆封商品购买后多少天内可以申请退款？”，点击“收藏为笔记”。进入导航中的“问答收藏”（页面标题为“问答笔记”），点击“编辑”填写主题“售后复习”并保存。未配置模型服务时，工作台也可摘录检索到的真实原文，完成收藏与来源回看。

在运行服务的终端按 `Ctrl+C` 停止，再用同一个数据库启动：

```sh
LOCAL_RAG_DB=./bookmark-demo.sqlite3 uv run rag-workbench serve
```

重新选择 `bookmark-demo` 并进入导航中的“问答收藏”（页面标题为“问答笔记”），搜索“退款”或“售后 退款”，打开保存的回答，点击引用来源核对原文。最后可删除不再需要的笔记。收藏保存在所选 SQLite 数据库中，重启服务后仍然保留；更换数据库或知识库时会显示对应范围内的笔记。

使用真实浏览器完成导入、提问、收藏、重启服务、搜索、引用回看和删除验证：

```sh
uv run playwright install chromium
uv run python scripts/smoke_answer_bookmarks.py
```

### 选择引用保存为笔记

如果只想沉淀回答中的部分依据，可在问答结果点击“保存引用笔记”，编辑“笔记标题”，勾选要保留的引用，并可在“选中片段（选填）”中填写这条笔记的具体原文摘录。保存后的问题、完整回答、所选引用、摘录及原始文档定位会保留在独立的“引用笔记”列表；原有“收藏为笔记”入口仍用于在导航“问答收藏”（页面标题为“问答笔记”）中保存收藏的问答。

可用退款须知样例体验。启动工作台并导入资料：

```sh
uv run rag-workbench collection add answer-notes-demo examples/answer_export/退款须知.md
uv run rag-workbench serve
```

打开 `http://127.0.0.1:8000`，切换到 `answer-notes-demo`，提问“未拆封商品购买后多少天内可以申请退款？”。点击“保存引用笔记”，把标题改为“未拆封商品退款期限”，只选择相关引用，可将原文中的具体摘录填入“选中片段（选填）”，随后保存。进入“引用笔记”，搜索“退款期限”，重新打开笔记并点击来源，核对原文摘录和定位；点击“导出 Markdown”下载可阅读、保留来源链接的笔记文件。没有配置模型服务时，工作台会引用检索到的原文，也可以完成此流程。

保存后还可以在笔记详情点击“编辑标题”重新命名。笔记和导出文件保留回答时的引用摘录、文档位置及来源链接，点击来源可回到对应知识库原文；离线时可阅读导出的文本，打开完整原文则需要工作台和资料仍可访问。

可通过真实浏览器自动完成导入、提问、选择引用、保存、搜索、来源回看及 Markdown 导出：

```sh
uv run python scripts/smoke_answer_notes.py
```

## 按项目建立知识库空间

每个资料集就是一个独立的知识库空间。空间中的文档和检索结果彼此隔离，切换空间后，网页的搜索、问答和出处都会使用当前空间。下面用两组退款规则演示创建空间、分别导入和提问：

```sh
uv run rag-workbench collection create 项目甲
uv run rag-workbench collection add 项目甲 examples/collections/项目甲
uv run rag-workbench collection create 项目乙
uv run rag-workbench collection add 项目乙 examples/collections/项目乙
uv run rag-workbench ask "签收后多久可以退款？退款何时到账？" --collection 项目甲
uv run rag-workbench ask "签收后多久可以退款？退款何时到账？" --collection 项目乙
```

回答项目甲问题时应引用 `退款规则.md` 中的 30 天和 5 个工作日；项目乙应引用同名资料中的 7 天和 2 个工作日。可用 `uv run rag-workbench collection list` 查看各空间的文档数量。CLI 问答通过 `--collection` 指定空间，不指定时沿用 `default`。

网页工作台通过“当前知识库空间”或搜索区的“检索资料集”下拉框切换空间，两个入口保持同步；顶部显示空间内的文档数和原文片段数，搜索区明确提示当前检索范围。可以在管理区新建、重命名或删除当前空间，在下方导入区把本机文件或文件夹加入当前空间，也可在资料列表将文档移动到其他空间或从当前空间移除。空间没有文档时，资料列表会提示导入资料。切换后直接在“提出问题”区域提问，点击答案中的来源即可查看对应原文位置。空间及其文档保存在本地数据库中，重启工作台后仍可切换使用。`default` 是不可重命名或删除的默认空间，兼容原有单知识库用法，仍可用 `local-rag import`、`local-rag search` 和未指定 `--collection` 的命令继续操作。

检索命中和回答来源会保留所属资料集、来源文件、原文摘录、位置及原文链接，便于区分不同空间中的同名文件。非默认资料集的 `/source/{id}` 链接带有 `collection` 参数，打开时会使用来源所属空间，而不是用另一个空间的同名文件替代。核对时应同时检查资料集、文件与摘录，不能仅凭文件名判断出处。

可运行下方冒烟测试验证网页 API 中的空间管理、资料导入、移动和移除、问答隔离、引用链接及重启持久化。测试使用独立临时数据库，不会修改默认知识库：

```sh
uv run python scripts/smoke_document_collections.py
```

## 并排比较多个知识库的回答

比较模式至少需要选择两个知识库。每个知识库都会独立检索并生成回答，结果并排列出，适合检查同一问题在不同资料集中的覆盖差异。

先将仓库中的两套退款规则分别导入知识库并启动工作台。

```sh
uv sync
uv run rag-workbench collection add 项目甲 examples/collections/项目甲
uv run rag-workbench collection add 项目乙 examples/collections/项目乙
uv run rag-workbench serve
```

1. 打开 `http://127.0.0.1:8000`，点击导航中的“知识库对比”，或在“提出问题”区域启用“比较多个知识库”。
2. 勾选“项目甲”和“项目乙”，输入“签收后多久可以退款？退款何时到账？”，点击“比较回答”。也可以在网页中创建知识库、分别导入这两个目录，再进行比较。
3. 在各库的回答列中查看答案和引用摘录，点击“打开引用原文”核对资料，再通过原文页的“返回资料工作台”继续提问。

如果从原文选段问答切换到多库比较，工作台会清除选段与追问历史并保留当前问题，提交后按所选知识库分别检索。

结果按知识库分列展示，每列包含该库的回答、引用数量、来源摘录和可点击的原文定位链接；没有匹配资料的知识库会明确显示空结果状态。桌面端可并排比较各列，手机端可按提示左右滑动查看其他回答。示例中的两份资料应分别给出以下依据。

| 知识库 | 申请全额退款的期限 | 审核通过后的到账时间 |
| --- | --- | --- |
| 项目甲 | 签收后 30 天内 | 5 个工作日内 |
| 项目乙 | 签收后 7 天内 | 2 个工作日内 |

资料覆盖不足的知识库会显示未找到相关内容，便于判断哪些库需要补充资料。未配置模型服务时，工作台会直接摘录检索到的原文，仍可比较资料并核对出处。

点击任一列中的“打开引用原文”，阅读器会打开该引用所属知识库的资料，并定位到对应段落或 PDF 页码。即使两个库中的文件同名，引用也会保留各自所属空间。可继续更换问题或勾选其他知识库，提交后查看新一轮结果。

在已安装 Playwright 及 Chromium 的开发环境中，可以运行真实浏览器冒烟流程，验证网页创建知识库、导入样例、同问比较、空库结果、手机横向浏览和逐条引用跳转。脚本会把数据库、日志和截图保存在 `$TMPDIR/knowledge-base-compare-smoke-*` 临时目录，并检查浏览器错误和 HTTP 5xx。

```sh
uv run --no-sync python scripts/smoke_knowledge_base_compare.py
```

冒烟流程还会核对桌面并排显示、手机左右滑动及切回单库问答，运行结果见[多知识库比较冒烟记录](examples/knowledge_base_compare/冒烟记录.md)。首次配置浏览器的方式请参阅 Playwright 安装说明；已有 Chromium 时无需重复下载。

## 表格浏览与精确计算

在工作台打开“表格”，将 CSV 或 XLSX 文件导入当前集合。可以选择工作表、浏览行、筛选记录，并计算数量、总和、平均值或分组汇总。结果会引用来源行和相关单元格，也可下载当前结果为 CSV。

命令行支持同样的精确计算：

```sh
uv run rag-workbench table-query examples/table_explorer/expenses.xlsx --sheet Expenses --operation sum --metric Amount --filter Category=Travel
uv run rag-workbench table-query examples/table_explorer/sales.xlsx --sheet Sales --operation sum --metric Revenue --group-by Region --out sales-by-region.csv
```

使用 `--operation rows` 导出筛选后的记录。重复传入 `--filter` 可组合条件，支持 `Amount>=100` 这样的比较和 `Category is blank` 这样的空单元格判断。`examples/table_explorer/` 中包含多工作表的费用与销售工作簿。运行 `uv run python scripts/smoke-table-explorer.py` 可验证命令行计算、集合导入、筛选、分组汇总、来源定位和 CSV 下载。

## 学习卡片

在工作台导航中打开“学习卡片”，选择当前知识库中的一份或多份文档，填写学习主题并选择卡片数量，然后点击“创建卡组”。也可以先在问答结果中勾选一条或多条引用，再点击“根据所选引用生成卡片”。工作台会带入当前问题作为主题，卡片会保留指向所选文档原文位置的出处链接。生成卡片需要先配置模型服务，配置方法见[配置模型服务](#配置模型服务)。

创建后可以直接编辑卡片的问题和答案，展开答案查看出处链接，或打开已保存的卡组继续学习。点击“练习卡组”后先回忆问题，再点击“显示答案”，并标记“已掌握”或“需要复习”。选择“待复习（未掌握）”可筛出尚未掌握的卡片，再次练习；卡片内容和掌握状态会自动保存。

命令行可以从所选资料生成卡组，并继续练习或导出：

```sh
uv run rag-workbench study create --collection demo --source refund-policy.md --topic "退款资格与处理时间" --count 8
uv run rag-workbench study practice DECK_ID --collection demo
uv run rag-workbench study export DECK_ID --collection demo --format tsv --out refund-cards.tsv
uv run rag-workbench study export DECK_ID --collection demo --format markdown --out refund-cards.md
```

重复传入 `--source` 可选择多份资料。Anki TSV 使用 UTF-8，包含问题和答案列，答案附带原文链接。已删除卡片不会出现在导出结果中。`examples/study_cards/water_cycle.md` 是一份小型示例资料。运行 `uv run python scripts/smoke-study-cards.py` 可验证资料导入、卡组保存、编辑、练习、来源跳转和导出。

CI 使用 `uv run python scripts/smoke-study-cards.py --fixture-model` 验收完整来源链接流程，无需配置外部模型；本地默认运行仍要求在环境中配置真实模型端点。

## 扫描 PDF 与 OCR

扫描 PDF 会沿用 PDF 文字提取，只对没有文字层的页面运行本机 Tesseract OCR。导入面板勾选“使用本地 OCR 识别扫描版 PDF 页面”即可识别中文和英文。处理提示会显示正在识别的页码、可搜索页数和已识别页数，资料列表会显示总页数、可搜索页数与 OCR 页数。识别结果按原始页码写入同一全文索引；搜索结果和问答引用可打开对应扫描页，并在“扫描页预览”和“识别文字”之间切换核对。OCR 在本机运行，无需云端或付费 OCR 服务。中英混排资料需要安装 `eng` 与 `chi_sim` 语言数据。

先安装免费的 Tesseract 和简体中文、英文语言数据，再安装项目 OCR 依赖。Debian 或 Ubuntu 可运行：

```sh
sudo apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-chi-sim
uv sync --extra ocr
```

macOS 可运行 `brew install tesseract tesseract-lang` 安装程序和语言数据。若 `tesseract --list-langs` 未同时列出 `eng` 与 `chi_sim`，请将这两个语言包放入 Tesseract 的 `tessdata` 目录。Windows 可从 [UB Mannheim Tesseract 安装说明](https://github.com/UB-Mannheim/tesseract/wiki)安装程序，在安装器中启用 English 与 Chinese (Simplified) 语言数据；也可从 [Tesseract tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast)下载 `eng.traineddata` 和 `chi_sim.traineddata`，放入 Tesseract 安装目录下的 `tessdata` 文件夹，并将程序目录加入 `PATH`。如果语言数据放在其他目录，请将 `TESSDATA_PREFIX` 设置为该 `tessdata` 目录。Debian、Ubuntu 和 macOS 也可使用上述仓库补齐缺少的语言文件。进入项目目录后运行 `uv sync --extra ocr` 安装 Python OCR 依赖，再运行 `tesseract --list-langs`，确认输出同时包含 `eng` 和 `chi_sim`。OCR CLI 的简体中文帮助可用以下命令查看：

```sh
uv run rag-workbench-ocr --help
```

随后启动工作台：

```sh
uv run rag-workbench serve
```

也可以从命令行识别 PDF 并加入资料集。命令会显示中文文件进度和逐页 OCR 进度：

```sh
uv run rag-workbench-ocr ingest examples/ocr_ingest/scanned-manual.pdf --collection ocr-demo
```

`examples/scanned_pdf/双语扫描样例.pdf` 是本仓库生成的两页纯图像 PDF，不含隐藏文字层。第 2 页有独特中文短语“归航物资请送至青竹仓库。”和英文短语 **LANTERN-QUARTZ-742**。在工作台选择并上传该文件，保持本地 OCR 选项开启。完成后搜索 `归航物资请送至青竹仓库` 或 `LANTERN-QUARTZ-742`，检查第 2 页识别内容，再打开搜索结果核对原始扫描页。重新生成样例的命令和平台相关说明见[示例说明](examples/scanned_pdf/README.md)。运行以下命令会启动真实工作台、上传样例、执行本地 OCR、搜索中英内容、检查回答引用及原页预览：

```sh
uv run python scripts/smoke_scanned_pdf.py
```

脚本会对真实启动的工作台执行 OCR 上传，搜索中文和英文短语，并核对识别预览、页码引用及原页内容。如果未配置模型服务，脚本会明确报告模型问答尚未验收，同时继续检查实际 OCR、索引和回跳。需要把真实模型问答也列为必须通过的项目时，先[配置模型服务](#配置模型服务)，再运行：

```sh
uv run python scripts/smoke_scanned_pdf.py --require-llm
```

2026-12-11 在安装 `eng`、`chi_sim` 语言包的 Linux 环境运行基础 smoke，进程以退出码 0 结束。实际输出确认中英文检索命中第 2 页、识别预览和原始 PDF 可读取、来源引用为“第 2 页 · OCR”，并成功打开原始扫描页。本次没有得到模型生成的回答，因此该次记录验证了 OCR、入库、检索、页码引用和原页回跳，未验收模型回答内容。

## 配置模型服务

未配置模型时，工作台仍可导入、检索并根据原文生成摘录式回答。配置 OpenAI 兼容接口或 Ollama 接口后，可由模型组织回答。使用本地 Ollama 时，需先在本机安装 Ollama；如果服务尚未运行，在一个终端启动并保持运行：

```sh
ollama serve
```

如果 Ollama 桌面应用已经启动服务，无需重复运行 `ollama serve`。另开终端准备模型；以下沿用 `llama3.2` 作为配置示例，已有其他适用模型时可改用其完整名称：

```sh
ollama pull llama3.2
ollama list
```

首次下载模型需要网络和足够的本机存储，实际下载量及运行内存取决于所选模型。确认模型出现在列表后，在启动工作台或验收脚本的同一终端中设置：

```sh
export LOCAL_RAG_BASE_URL=http://127.0.0.1:11434/v1
export LOCAL_RAG_MODEL=llama3.2
```

Windows PowerShell 使用：

```powershell
$env:LOCAL_RAG_BASE_URL="http://127.0.0.1:11434/v1"
$env:LOCAL_RAG_MODEL="llama3.2"
```

然后在同一终端执行 `uv run rag-workbench serve`。已经运行的服务需先按 `Ctrl+C` 停止，再从已设置变量的终端重新启动。

需要身份验证的服务还需设置 `LOCAL_RAG_API_KEY`。也支持 `OPENAI_BASE_URL`（或 `OPENAI_API_BASE`）、`OPENAI_MODEL` 和 `OPENAI_API_KEY`，同类配置以 `LOCAL_RAG_*` 为先。如需使用 Ollama 原生接口，可将 `LOCAL_RAG_BASE_URL` 指向 `http://127.0.0.1:11434`。

使用托管的 OpenAI 兼容服务时，将 `LOCAL_RAG_MODEL` 或 `OPENAI_MODEL` 设置为账户可用的模型 ID。若配置了 API 密钥但未指定模型，默认使用 `gpt-4o-mini`，个别服务提供商可能不支持该模型。

模型请求会向所配置的服务发送当前问题、问答历史和本轮检索片段；资料索引与笔记仍保存在本地数据库。模型服务调用失败时，工作台可退回摘录式回答并显示提示；验证模型连接时请核对回答模式和提示，不能仅凭收到回答判断模型已正常调用。

## 批量问答

可以使用 JSON 或 YAML 问题集对命名集合批量提问。将目录作为 `--collection` 参数传入时，工具会将目录导入为同名托管集合。每次运行及其引用会保存在集合所用的 SQLite 数据库中。

```sh
uv run batch-answers run examples/batch_answers/questions.yaml \
  --collection examples/batch_answers/demo --offline \
  --export /tmp/batch-answers.html
```

缺少相关证据的问题会标记为未回答。支持导出 `.md`、`.csv` 和 `.html`。Markdown 与 HTML 会链接到本地来源文件，并在适用时提供 PDF 页码链接。可通过 `uv run batch-answers list --collection demo` 查看运行记录，通过 `uv run batch-answers rerun RUN_ID QUESTION_NUMBER --collection demo` 重新回答单个问题，也可通过 `uv run batch-answers export RUN_ID --collection demo --format html --out answers.html` 导出已有结果。

运行 `uv run python scripts/smoke_batch_answers.py` 可在临时数据库中执行命令行端到端流程并生成 HTML 报告。浏览器工作台的“批量问答”视图支持上传 `.yaml`、`.yml` 或 `.json` 问题集，查看已保存运行记录、重新回答单个问题，并下载 Markdown、CSV 或 HTML。

## 可编辑术语表

术语表用于阅读陌生领域的资料。它从选定文档中整理术语、缩写和别名，并保留出现原句与可点击的来源位置。只有原文明确给出含义时，释义才标记为“原文定义”；用户或模型补充的解释会注明来源。摘句和位置始终来自资料，解释可以单独编辑。术语表独立保存，不会改动常见问题手册。

可以从浏览器导入资料，也可以先用命令行准备示例集合：

```sh
uv run rag-workbench collection create glossary-demo
uv run rag-workbench collection add glossary-demo examples/glossaries
uv run rag-workbench serve
```

打开 `http://127.0.0.1:8000` 并切换到 `glossary-demo`，进入“术语表”后选择要整理的资料，点击“生成候选”，勾选要保留的词条并创建术语表。可手动新增词条，编辑并保存解释；再次打开术语表时，修改仍会保留。搜索可以定位术语，合并可以整理重复词条。点击原文摘句或来源链接会在阅读器中打开对应资料位置。Markdown 与 CSV 导出包含当前术语、别名、解释、解释来源、原文摘句和来源位置。

`examples/glossaries/检索与来源定位技术说明.md` 是原创中英混合技术资料。资料明确解释了 RAG、Chunking、Embedding、Citation span 和 OCR，也在上下文中提到 BM25、Reranker、混合检索等术语。后几项可以作为候选，但资料没有逐项定义它们，不能把补充解释标记为原文定义。样例目录中的说明列出了定义句与上下文提及，可用于核对摘句、来源位置和解释来源。首次运行浏览器验收前安装 Chromium，再执行真实界面冒烟流程：

```sh
uv run playwright install chromium
uv run python scripts/smoke_glossaries.py
```

脚本通过浏览器上传资料，检查候选词条的保留与排除、编辑释义后的持久化、来源跳转，以及 Markdown 和 CSV 下载。

## 常见问题手册

常见问题手册用于整理已经核对过的工作台问答。它会保存当前答案和引用的原文摘录，后续编辑问题或答案不会重新生成内容。手册及条目会保存在本地，刷新页面后仍可继续编辑。

先按[配置模型服务](#配置模型服务)配置一个可用的模型服务，然后在工作台导入资料并提问：

```sh
uv run rag-workbench collection create faq-demo
uv run rag-workbench collection add faq-demo examples/faq/handbook.md
uv run rag-workbench serve
```

在浏览器中切换到 `faq-demo` 资料集，围绕导入资料提出问题。检查回答和引用原文后，点击该问答旁的“加入手册”，新建手册或选择已有手册。打开“常见问题手册”页面即可修改条目的问题和答案、调整顺序或删除条目。详情页保留每条问答当时引用的原文摘录、来源名称和位置，点击来源可回到工作台阅读器查看原文。

手册准备好后，分别导出 Markdown 或 HTML。Markdown 适合继续编辑，HTML 是包含目录、问答、原文摘录与来源信息的单文件，可直接发给同事。关闭工作台后仍能在浏览器中打开 HTML 阅读引用依据。

`examples/faq/handbook.md` 和 `examples/faq/questions.txt` 是本仓库的手册示例资料和问题清单。运行 `uv run python scripts/smoke-faq-books.py` 可通过真实问答接口验证手册编辑与持久化、来源阅读器定位以及两种导出格式。安装 Playwright 和 Chromium 后，脚本会使用浏览器界面完成流程；使用 `--require-browser --require-configured-model` 可要求真实浏览器和已配置模型服务均通过。

## 从问题清单构建 FAQ

创建集合、导入手册示例并生成可分享的 FAQ：

```sh
uv run rag-workbench collection create faq-demo
uv run rag-workbench collection add faq-demo examples/faq/handbook.md
uv run rag-workbench faq build --collection faq-demo --questions examples/faq/questions.txt --out build/faq.html
```

可直接在浏览器打开 `build/faq.html`。其中引用包含所需的来源内容，因此工作台关闭后仍可使用。将输出文件改为 `build/faq.md` 可生成 Markdown。每行是一道问题，没有匹配证据的问题会保留为未回答状态。

在浏览器工作台打开“FAQ 构建器”，选择当前集合中的资料并输入问题，即可在原文旁生成答案。下载前可以编辑、调整顺序或移除问题。每个集合的 FAQ 草稿会在页面重新加载后保留。

## 验证

### 基础命令行冒烟

在仓库根目录执行，无需浏览器、OCR 或模型服务，也无需事先启动工作台：

```sh
uv sync
uv run python scripts/smoke_workflow.py
uv run python scripts/smoke_directory_sync.py
```

两项流程均使用临时资料和独立数据库。`smoke_workflow.py` 覆盖导入、按集合与来源筛选提问、更新重新索引、移除资料及引用检查；`smoke_directory_sync.py` 覆盖目录增删改同步和目录、知识库之间的隔离，结束后清理临时数据。

### 资料集切换与检索隔离冒烟

在仓库根目录运行，无需事先启动工作台、OCR 或模型服务；需要 Playwright 和可用的 Chrome/Chromium。`uv sync` 会安装 Playwright；脚本优先使用 PATH 中的 `google-chrome`、`chromium` 或 `chromium-browser`，已有可用浏览器时无需下载。若没有系统浏览器，首次运行前另执行 `uv run playwright install chromium`。

```sh
uv sync
uv run --no-sync python scripts/smoke_rag_collection_switcher.py
```

脚本自行启动真实本地 HTTP 服务，在临时数据库中创建两个资料集并分别导入不同资料，再用真实浏览器切换资料集、检查检索范围、来源文件和原文摘录，并打开来源核对命中位置；同时确认其他资料集不会返回范围外的命中。流程结束后停止服务并清理临时资料，不会修改默认知识库。该命令也纳入 CI；网页选择器的使用方式见[切换资料集与追溯来源](#切换资料集与追溯来源)。

### 指定资料问答的端到端验收

先按[快速开始](#快速开始)安装 Git、uv 和 Python，并进入仓库根目录。以下流程不需要 OCR；首次运行需安装开发依赖和 Chromium：

```sh
uv sync --dev
uv run playwright install chromium
```

Linux 若提示缺少浏览器系统依赖，使用 `uv run playwright install --with-deps chromium`。随后按[配置模型服务](#配置模型服务)安装并启动本地 Ollama，下载模型；默认验收必须实际调用可用模型，不会把摘录式回答算作模型通过。在已启动 Ollama 且已下载 `llama3.2` 的 macOS / Linux 终端中，可直接执行：

```sh
export LOCAL_RAG_BASE_URL=http://127.0.0.1:11434/v1
export LOCAL_RAG_MODEL=llama3.2
uv run python scripts/smoke_question_source_filters.py
```

Windows PowerShell 使用以下等价命令：

```powershell
$env:LOCAL_RAG_BASE_URL="http://127.0.0.1:11434/v1"
$env:LOCAL_RAG_MODEL="llama3.2"
uv run python scripts/smoke_question_source_filters.py
```

若使用其他已配置的兼容服务或本地模型，沿用对应的 `LOCAL_RAG_BASE_URL`、`LOCAL_RAG_MODEL` 和必要的 `LOCAL_RAG_API_KEY`，不要复制覆盖为示例值。脚本自行启动工作台并导入三份差旅与会议室样例，使用独立数据库，无需预先手动启动工作台或向默认知识库导入资料。

验收通过真实浏览器选择新版、旧版和无关资料，核对提问请求、实际检索范围、模型回答、引用与原文回跳，并检查多选、搜索、清除选择和恢复全库。新版应依据 500 元条款，旧版应依据 300 元条款；只选会议室资料时应明确未命中，不能借用未选差旅制度作答。

脚本使用独立临时数据库，结果通过终端输出；失败时查看异常信息以及临时工作目录中的服务日志。结合请求和响应记录、引用原文与服务日志核对本次结果，不要只凭终端出现“回答”判断模型正常。模型验收是否通过，以本次实际输出为准。

模型尚未准备好、服务不可达或模型调用失败时，默认流程不能报告完整通过。若只排查资料选择与检索链路，可显式运行：

```sh
uv run python scripts/smoke_question_source_filters.py --retrieval-only
```

`--retrieval-only` 仅验证检索与网页交互，不验收真实模型生成；即使该模式完成，也不能据此宣称指定资料问答已完整通过。准备好模型后，需重新运行不带 `--retrieval-only` 的命令。

### 指定来源问答的独立冒烟与证据

集中手动步骤见[从冷启动复现指定来源问答](#从冷启动复现指定来源问答)。在仓库根目录同步开发依赖，优先复用已安装的 Playwright Chromium，无需重复下载。只有尚未安装 Chromium 时才执行 `uv run --no-sync playwright install chromium`；Linux 若同时缺少浏览器系统依赖，改用 `uv run --no-sync playwright install --with-deps chromium`。

在 macOS 或 Linux 启用项目环境后运行脚本，无需预先导入样例或启动工作台：

```sh
uv sync --dev --locked
. .venv/bin/activate
export RAG_SOURCE_SCOPE_EVIDENCE_DIR="${TMPDIR:-/tmp}/rag-source-scope-evidence"
python3 scripts/smoke_rag_source_scope.py
```

也可以不启用环境，直接用 `uv run --no-sync python scripts/smoke_rag_source_scope.py`。Windows PowerShell 同步依赖后，先设置 `$env:RAG_SOURCE_SCOPE_EVIDENCE_DIR="$env:TEMP\rag-source-scope-evidence"`，再使用这条 `uv run` 命令。

脚本使用独立临时数据库和真实本地服务，导入三份项目样例，核对单选、多选、切换、清除选择、所选范围无结果以及引用原文回看。按本次终端输出定位证据目录，结合截图、请求与响应记录和服务日志，核对来源标题、实际检索范围、命中摘录及无结果场景；以脚本本次退出状态判断是否通过，不要只看页面出现了回答。

这条冒烟纳入 CI，并保留验收证据；原有来源筛选与模型端到端验收入口仍然保留。它验证本地检索与引用链路，不要求真实模型生成，不能据此宣称模型回答质量通过。需要验收真实模型时，继续执行上节不带 `--retrieval-only` 的模型流程。

### 中文资料导入与引用验证

主验收脚本通过真实工作台上传会议室中文资料，再从本地文件夹导入退款中文资料、英文徒步指南和扫描版手册。Debian 或 Ubuntu 可先安装 Tesseract 的英文与简体中文语言包、项目依赖和 Chromium：

```sh
sudo apt-get update
sudo apt-get install -y tesseract-ocr tesseract-ocr-eng tesseract-ocr-chi-sim
uv sync --dev --extra ocr
uv run playwright install --with-deps chromium
uv run python scripts/smoke_rag_folder_import_recovery.py
```

脚本通过与 CI 同一套验收实现启动独立的临时工作台和数据库，先在网页上传会议室使用须知并提问，打开“两小时”引用核对原文；再用网页文件夹选择器导入退款须知、英文徒步指南和扫描 PDF，检查递归预览、逐文件导入结果、三份资料的问答与引用原文，以及连续追问和新会话。扫描 PDF 的识别在本机运行，不需要模型服务。日志、请求与响应记录和截图会保留在脚本打印出的 `folder-import-smoke-*` 临时目录。CI 继续原样执行 `uv run --no-sync python scripts/smoke_folder_import.py`。

本次恢复的复现步骤、实跑范围及历史 CI 日志缺口见[文件夹导入恢复验收记录](docs/验收/文件夹导入恢复/README.md)。本地通过不等同于最终提交的远端 CI 已全部通过。

也可手动导入仓库附带的三份简体中文资料，检查差旅制度的答案与来源文件筛选。以下命令在 macOS 或 Linux 的仓库根目录运行；工作台退出时会删除本次临时数据库：

```sh
(
  set -eu
  temp_root=${TMPDIR:-.tmp}
  mkdir -p "$temp_root"
  workdir=$(mktemp -d "$temp_root/local-rag-chinese-citations.XXXXXX")
  trap 'rm -rf "$workdir"' EXIT
  export LOCAL_RAG_DB="$workdir/collection.sqlite3"
  uv run rag-workbench collection add zh-citation-demo examples/question_source_filters
  uv run rag-workbench serve
)
```

在浏览器选择 `zh-citation-demo`，提问“国内公务出差住宿报销上限是多少？”，检查回答中的“500 元”以及 2025 版差旅制度引用，点击引用打开原文核对。再用“按来源文件筛选”搜索 `差旅报销制度_2025版.md`，确认显示新版引用；搜索 `会议室使用须知.md` 应没有匹配项，清空搜索后应恢复全部引用。随后提问“会议室单次预约最长可以预约多久？”，单独核对回答中的“两小时”，并点击会议室引用打开原文。未配置模型服务时会使用摘录式回答；设置了 `LOCAL_RAG_MODEL`、`LOCAL_RAG_BASE_URL` 或 `OPENAI_*` 等模型环境变量时，回答措辞会受模型配置影响，核对引用摘录和原文内容。

只需额外验收回答后的来源文件筛选控件时，可运行以下独立浏览器脚本。它会自行导入同一组样例资料并使用临时数据库：

```sh
uv run python scripts/smoke_source_file_filter.py
```

### 单文件失败后的恢复冒烟

运行以下命令验证批量导入在一个文件失败后仍会继续处理其他文件，并立即完成问答：

```sh
uv run python scripts/smoke_current_pytest_recovery.py
```

脚本使用临时资料和独立数据库，不会修改默认知识库。它检查 2 个文件成功导入、1 个空文件失败，且成功资料仍可立即被问答检索并返回正确来源；是否通过以本次实际输出为准。

### 两份中文资料的持久化与引用核查

完成快速开始中的 `uv sync --dev` 后，在仓库根目录运行：

```sh
uv run --no-sync python scripts/smoke_rag_import_citation_recovery.py
```

该 RAG 命名入口复用 CI 中的 `smoke_import_citation_recovery.py` 实现：脚本在系统临时目录生成两份不同的合成中文资料，分别调用正式 CLI 的 `import` 入口；随后核对 SQLite 正文持久化、互不相同的资料 ID，以及独立 CLI 进程的 `documents` 重载结果。再通过正式 `serve` 入口启动本地服务，逐份调用 `/api/ask`，核对检索范围、引用资料 ID、文件路径、资料集、逐字摘录和 `/source/{id}` 原文页面。

这是仓库本地 `extractive` 摘录式回放：脚本清除子进程的模型环境变量，不调用外部模型，也不以生成质量代替引用断言。成功输出只含校验状态和临时资料/片段 ID，不打印问题、正文或绝对路径；退出时停止服务并自动删除临时数据库、正文与日志，不修改默认资料库。失败时异常仍保留合成资料的诊断信息。实际脱敏成功输出、前序修复提交对应关系和工作流复核记录见[资料导入与引用恢复复核](docs/验收/资料导入与引用恢复复核-20261218.md)。

### 当前 HEAD 的 CI 恢复验证

在 macOS / Linux 的仓库根目录执行以下命令。沿用已提交的 `uv.lock`，不要为了验收刷新锁文件或直接替换其中的下载地址；`--locked` 会在依赖声明与锁文件不一致时停止。虚拟环境与缓存均放在 `$TMPDIR` 下的独立临时目录，不复用仓库 `.venv` 或已有缓存。

```sh
(
  set -eu
  workdir=$(mktemp -d "${TMPDIR:-/tmp}/local-rag-ci-recovery.XXXXXX")
  trap 'rm -rf "$workdir"' EXIT
  export UV_PROJECT_ENVIRONMENT="$workdir/venv"
  export UV_CACHE_DIR="$workdir/uv-cache"
  uv sync --python 3.11 --dev --extra ocr --extra audio --locked
  uv run --no-sync python scripts/smoke_current_head_ci_recovery.py
  uv run --no-sync python scripts/smoke_rag_import_citation_recovery.py
  uv run --no-sync pytest -q
)
```

Python 3.11 与 CI 配置一致；该片段只检查导入、问答引用和完整 pytest，不替代 `.github/workflows/ci.yml` 中的构建、wheel 安装、Ruff、密钥检查及全部浏览器、OCR、音频冒烟。首次执行完整工作流还需按 YAML 安装系统依赖与 Chromium。具体结果以实际输出为准；本地验证不代表远端 CI 已通过，仍需查看对应提交的 GitHub Actions 结果。

### 普通连续追问的浏览器冒烟

首次运行浏览器流程前安装 Chromium；以后可直接运行脚本：

```sh
uv run playwright install chromium
uv run python scripts/smoke_followup_context.py
```

Linux 若提示缺少浏览器系统依赖，可使用 `uv run playwright install --with-deps chromium` 安装。脚本会自行启动服务、使用独立临时数据库，并通过真实浏览器建库、导入资料、连续提问和核对引用，无需模型或 OCR 配置。它还会检查会话回看、新建会话和新浏览器上下文的隔离，以及浏览器控制台、页面和网络请求错误。

脚本将日志、请求与响应 JSON、截图保留在系统临时目录下的 `followup-context-smoke-*` 目录；设置了 `TMPDIR` 时使用该位置，实际路径会在运行结果中显示。

### 单份来源刷新的浏览器冒烟

完成快速开始中的安装后，在仓库根目录运行。尚未安装开发依赖时先执行 `uv sync --dev`；仅首次运行浏览器流程、且本机尚无 Playwright Chromium 时执行 `uv run playwright install chromium`。已有可用浏览器时无需重复下载；Linux 若提示缺少系统依赖，可参考上一节的安装方式。

```sh
uv run --no-sync python scripts/smoke_source_refresh.py
```

脚本会自行启动真实工作台，在临时目录创建两份合成本地资料，通过网页逐份导入并检查初始检索；随后修改其中一份文件，点击该来源的“刷新来源”，核对新内容可检索、旧内容已移除，另一份资料不受影响。流程还会验证按来源筛选提问、引用原文和 Markdown 引用导出，以及源文件不可读时刷新报错、上次成功建立的索引仍可检索。脚本使用独立临时数据库，无需模型或 OCR 服务，也不会修改默认知识库。

证据默认写入系统临时目录；可用 `SOURCE_REFRESH_EVIDENCE_DIR` 指定保留位置。例如在 macOS / Linux 下，将证据放在 `$TMPDIR/source-refresh-evidence`（未设置 `TMPDIR` 时使用 `/tmp`）：

```sh
SOURCE_REFRESH_EVIDENCE_DIR="${TMPDIR:-/tmp}/source-refresh-evidence" \
  uv run --no-sync python scripts/smoke_source_refresh.py
```

原有 `REFRESH_SELECTED_SOURCE_EVIDENCE_DIR` 环境变量仍兼容。产物包括刷新前、刷新后和源文件不可读时的页面截图、步骤记录、浏览器诊断 JSON 与脱敏服务日志；以本次脚本退出状态和输出判断是否通过。

### 开发检查与功能专项

完整开发检查：

```sh
uv run pytest -q
uv run ruff check .
uv run python scripts/check_secrets.py
uv build
```

以下专项流程按需运行。浏览器流程需先安装 Chromium；文件夹混合资料和扫描 PDF 流程还需按[扫描 PDF 与 OCR](#扫描-pdf-与-ocr)安装 Tesseract 及 `eng`、`chi_sim` 语言数据。学习卡片流程默认需要可用模型服务；各对照脚本会单独报告是否完成模型真实调用验收，`--retrieval-only` 仅检查检索流程。

```sh
uv run python scripts/faq_workflow.py
uv run python scripts/compare_walkthrough.py
uv run python scripts/smoke_document_compare.py
uv run python scripts/smoke_library_catalog.py
uv run python scripts/smoke_knowledge_archive.py
uv run --extra ocr python scripts/smoke_folder_import.py
uv run python scripts/smoke_knowledge_base_compare.py
uv run python scripts/smoke_source_compare.py
uv run python scripts/smoke_comparison_matrices.py --retrieval-only
uv run python scripts/smoke-study-cards.py
uv run python scripts/smoke-table-explorer.py
uv run --extra ocr python scripts/smoke_scanned_pdf.py
uv run python scripts/smoke_chat_pins.py
uv run python scripts/smoke_answer_bookmarks.py
uv run python scripts/smoke_inline_document_ask.py
uv run python scripts/smoke_source_annotations.py
uv run --no-sync python scripts/smoke_source_passage_preview.py
```

`smoke_inline_document_ask.py` 使用真实浏览器在临时数据库中导入 `examples/answer_export/退款须知.md`，验证选中原文提问、结合文档上下文追问、点击来源引用，以及返回并恢复原文选区。

### 本地文件夹导入验证

在 macOS / Linux 终端的仓库根目录执行以下命令，可验证递归同步、未变化跳过、内容变化更新和源文件删除清理，无需浏览器、OCR 或模型服务。资料和 `LOCAL_RAG_DB` 指向的数据库均放在临时目录，退出子 shell 时自动清理，不会修改默认知识库或当前 shell 的数据库设置。Windows 用户可直接运行下方的 `smoke_directory_sync.py`。

```sh
(
  set -eu
  workdir=$(mktemp -d "${TMPDIR:-/tmp}/rag-directory-sync.XXXXXX")
  trap 'rm -rf "$workdir"' EXIT
  export LOCAL_RAG_DB="$workdir/collection.sqlite3"
  mkdir -p "$workdir/docs/nested"
  printf '退款申请期限为 30 天。\n' > "$workdir/docs/refund.md"
  printf '周一至周五提供支持。\n' > "$workdir/docs/nested/support.txt"
  uv run rag-workbench collection add folder-demo "$workdir/docs"
  uv run rag-workbench collection add folder-demo "$workdir/docs"
  printf '退款申请期限为 45 天。\n' > "$workdir/docs/refund.md"
  uv run rag-workbench collection add folder-demo "$workdir/docs"
  rm "$workdir/docs/nested/support.txt"
  uv run rag-workbench collection add folder-demo "$workdir/docs"
)
```

四次 JSON 结果应依次为：首次同步 `added: 2, updated: 0, deleted: 0, unchanged: 0`；重复同步 `added: 0, updated: 0, deleted: 0, unchanged: 2`；修改后同步 `added: 0, updated: 1, deleted: 0, unchanged: 1`；删除 `support.txt` 后同步 `added: 0, updated: 0, deleted: 1, unchanged: 1, removed: 1`。`imported` 始终等于 `added + updated`，`documents` 依次为 `2`、`2`、`2`、`1`，`errors` 均为空列表。

真实命令行的目录隔离和完整增删改同步可额外运行：

```sh
uv run python scripts/smoke_directory_sync.py
```

该脚本使用临时资料目录与数据库，通过真实命令行验证新增、重复同步、更新、删除清理、清空目录及目录和资料集隔离，并核对检索来源与旧内容不再命中；结束后自动清理临时数据，无需启动服务。

完整网页冒烟还需 Chromium 和本地 OCR 依赖。先按[扫描 PDF 与 OCR](#扫描-pdf-与-ocr)安装 Tesseract 及 `eng`、`chi_sim` 语言数据，再运行：

```sh
uv run --extra ocr playwright install chromium
uv run --extra ocr python scripts/smoke_folder_import.py
```

脚本在临时目录中复制混合资料并创建独立数据库，启动真实工作台，验证文件夹选择、递归预览、逐文件结果、三类资料的离线问答和引用原文、两轮追问以及新会话隔离；结束时关闭服务，不会修改默认知识库。请求/响应 JSON、服务日志与截图会保留在运行时打印的 `folder-import-smoke-*` 目录，便于复核。

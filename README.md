# 社区影展字幕台

编辑向放映员交付固定稿，放映员核对校样并开场。主备台生成字幕，显屏台记录实际出画，交班员从散场件核对观众所见。`samples/program.json` 中甲、乙的开场同为「请跟我走」，引用后句在两种语境下分别是「到东厅」和「到西厅」。

## 运行

使用 Python 3.11 标准库。在项目根目录运行以下命令。

```sh
python3 -B -m screen.http --db festival.sqlite3 --port 8765
python3 -B check_project.py
python3 -B demo.py
```

完整回归入口 `check_project.py` 随平台物化提供。演示使用测试临时目录，实际启动显屏、主台和备用台三个环回监听器，执行两种接替、原号复领和散场核读。断言失败时命令返回非零。服务启动会建立缺失的 SQLite 表，反复启动保留既有数据。样例由客户端提交。

默认 `all` 角色在一个端口提供全部接口。也可用同一数据库分别启动 `--role control`、`--role main` 和 `--role backup`，各指定不同端口。`control` 提供除新渲染和渲染复投之外的接口，两个渲染台各提供自己台号的 `/render_cue`。已提交的主台候选可在 `control` 读取或投递，主台监听器可以独立退出。

## HTTP 契约

所有业务入口都接收 `POST` 和 `Content-Type: application/json`。成功为 200 和业务 JSON，失败为 `{"error":"业务码"}`。场次号、请求号、台号、节目名和引路人编号用非空字符串。稿版号、校样号、件号及句号用正整数。下表列出请求字段，括号内为可选字段。

| 路径 | 请求字段 | 成功结果 |
| --- | --- | --- |
| `/publish` | `program`, `guides`, `cues` | 固定发行版，含 `edition_id` |
| `/read_edition` | `edition_id` | 原发行版 |
| `/proof_preview` | `edition_id`, `preset_guide` | 含 `proof_id` 的固定校样 |
| `/read_proof` | `proof_id` | 原校样 |
| `/open` | `session_id`, `proof_id`, (`capture`) | 场次、绑定稿版及当前台；启用核认时公布 `capture_mode` |
| `/render_cue` | `session_id`, `station`, `cue_no`, `request_id`, (`basis`) | 可投递候选，含 `render_id` |
| `/read_render` | `session_id`, `request_id` | 已提交的原候选 |
| `/show_cue` | `session_id`, `render_id`, `request_id`, (`phase`) | 实显原执，准备阶段可返回在办状态 |
| `/read_show` | `session_id`, `request_id` | 已成立的实显原执 |
| `/takeover` | `session_id`, `station` | 当前台及 `visible_guide` |
| `/screen_frame` | `session_id` | 当前画面的 `text`，角标口径另带 `mark` |
| `/capture_window` | `session_id`, `window_id` | 无角标口径的两拍窗 `window_id`, `start_tick`, `end_tick` |
| `/capture_check` | `session_id`, `capture_id`, `text`, `sample_tick`, (`mark`/`window_id`) | 截图首执，含 `show_id`, `sequence`, `edition_id` |
| `/close` | `session_id`, `request_id` | `manifest_id` |
| `/read_close` | `manifest_id` | 固定散场清单，核认场另含冻结的 `capture` |

`guides` 是 `guide_id` 和 `hall` 对象的数组。`cues` 是句目数组。每句有 `cue_no`、`kind`，`opening` 另有 `guide_id`、`text`，`reference` 另有 `template`，`fixed` 另有 `text`。发行按句号升序冻结。引用模板包含且只包含一个字面占位符 `{hall}`。一个身份可以有不止一条开场。校样引用选用预置身份在稿序中的第一条开场作为出处。全为固定句的稿也可携带校样用词条。

现场开场不沿用校样的预置身份。引用渲染省略 `basis` 或传 `null` 时，使用受理时的实显出处。显式 `basis` 为 `{"edition_id":1,"guide_id":"甲","source_cue":10}` 这样的稿内出处，可用于准备指定语境的候选。只有引用可以显式指定依据。渲染复投继续使用原请求参数。自动取依据的复投仍传自动方式，返回办理时保存的原候选。新渲染由当前台受理，已办理的同参请求仍可复领。`visible_guide` 包含当前 `basis` 和产生它的 `source_show_id`，没有实显开场时为 `null`。

`show_cue` 默认 `phase` 为 `commit`，受理后立即裁决。`phase: "prepare"` 只用原号受理并返回 `status: "pending"`，可按同号同候选再次请求 `commit`。阶段字段控制本次办理动作，原号绑定的参数为候选。首投在提交时判断资格，渲染成功和出画受理本身均不推进序号。引用依据失效时返回 `stale_basis`，这一笔结清为拒绝。实显原执含 `sequence`、`text`、`edition_id`、`cue_no`、`basis` 和 `source_show_id`。引用关联该次裁决时已经实显的开场原执。固定句的两项出处字段为 `null`。全固定稿须按稿序出画。每个出画原号最多产生一份实显原执。

不存在的记录返回 404。`read_show` 在没有原执时返回 `not_shown`。无效参数或稿件返回 400。例如重复句号、缺失词条或无效校样预置身份。冲突返回 409。例如 `request_conflict`、`stale_basis`、`unresolved_reference`、`station_inactive`、`session_closed`、`pending_show`。已实显的原号同参复投返回已存原执，适用出处变化及场次结束后也可查回。仍有受理未结的出画时散场返回 `pending_show`，结清后可重试同一散场号。仅完成渲染的候选不阻塞散场。散场件按实显序号冻结，同号复领件号，从件号读回已存内容。

## 单屏截图核认

`/open` 传 `capture: true` 启用单屏截图核认，每场只收一张截图；省略或传 `false` 为普通场，行为与原来一致，散场件也不含 `capture`。全服务只采用一种取景口径，由 `common.CAPTURE_MODE` 统一公布（默认 `mark`），启用核认的场次在 `/open` 结果中得到 `capture_mode`，同一服务不会混用两种口径。

- 角标口径（`mark`）：每次实显在画面上带唯一角标 `mark-{sequence}`，文字相同的不同实显靠角标区分，换屏只换当前角标、不改历史原执。`/screen_frame` 返回当前可见的 `text` 与 `mark`。
- 无角标口径（`window`）：`/screen_frame` 只返回 `text`；`/capture_window` 为当前画面开两拍窗，范围含起拍、到截止拍结束且不含截止拍。同场至多一个有效窗，窗内再开返回 `window_active`（409），截止后可用新窗号重开。截止拍之前提交的首次实显核认返回 409，截止拍起照常受理。
- 准备（`phase: "prepare"`）、复领和接管只办理原执，不改变画面。

`/capture_check` 凭取景时的角标或窗号、字幕文字和共用拍钟核认。同场、同截图号且全部采样字段一致才复领已存首执；已签号改参或同场再交第二张截图返回 `request_conflict`（409）。窗外取样、窗号不符、角标无对应实显或证据文字与所拍实显不符返回 `capture_mismatch`（409）；口径与证据不匹配（如角标场开窗、两项证据都给或都不给）返回 400。迟报仍归取景时的原出画号、序号和稿版：例如在 `s10` 取景、`s20` 已出画后才上传，首执的 `show_id` 仍为 `s10`、`sequence` 仍为 1。

核认场没有截图首执时散场返回 `capture_pending`（409），即欠首执不能散场；散场件保存完整实显序（`lines`）和那张截图首执（`capture`），封存后迟到的核认仍可受理，但不改变已冻结的散场件。实显原执新增 `shown_tick` 记录出画当拍（共用拍钟，旧数据缺省为 `null`）。普通场和旧件照常。

## 样例请求

先向 `/publish` 发送 `samples/program.json`。把回包里的稿号传给 `/proof_preview`，例如 `{"edition_id":1,"preset_guide":"甲"}`。随后用返回的校样号调用 `/open`，例如 `{"session_id":"晚场","proof_id":1}`。向主台渲染第 10 句，提交 `{"session_id":"晚场","station":"main","cue_no":10,"request_id":"r10"}`。向显屏台投递 `{"session_id":"晚场","render_id":"r10","request_id":"s10"}`。此后用同样的入口生成并显示第 30 句，按 `s10` 或后句的出画号查询原执。由 `/close` 和 `/read_close` 完成封存与核读。

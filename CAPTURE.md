# 现场截图核认接口

`README.md` 说明已有业务接口。下表约定截图核认所用的 JSON 字段，新业务请求仍使用 POST。

| 路径 | 请求字段 | 成功结果 |
| --- | --- | --- |
| `/open` | 原字段，可选布尔值 `capture`，省略按 `false` | 启用时在原结果中公布 `capture_mode`，值为 `mark` 或 `window` |
| `/screen_frame` | `session_id` | 当前实际可见的 `text`。角标口径同时返回画面上的 `mark` 字符串 |
| `/capture_window` | `session_id`, `window_id` | 无角标口径使用，返回 `window_id`, `start_tick`, `end_tick` |
| `/capture_check` | `session_id`, `capture_id`, `text`, `sample_tick`，再提交 `mark` 或 `window_id` 中适用的一项 | 截图首执，含 `session_id`, `capture_id`, `show_id`, `sequence`, `edition_id` |
| `/read_close` | `manifest_id` | 核认场散场件在原清单结果中增加 `capture`，其值为固定的截图首执；普通场和旧件不含该键 |

`show_id` 对应原实显首执的 `request_id`。窗号和截图号为非空字符串，分别在场内识别原窗及截图。`sample_tick` 是取景当拍的整数拍（允许 0），窗有效范围含起拍、到截止拍结束且不含截止拍。每场只收一张截图：截图首执在场内唯一，同一场、同一截图号及提交的全部采样字段一致时复领原首执；已签号改参或换号再交均返回 409 `request_conflict`。

取景器模拟一张读到的画面，保留原样字幕、可见角标及共用拍钟的采样拍。无角标取景时它还随样保留现场开窗得到的窗号。取景证据限这些可观察字段，核认可检查字段间的矛盾，例如甲帧依据搭配「到西厅」。本服务处理 JSON 取景回报。

全服务只采用一种口径（`common.CAPTURE_MODE`，默认 `mark`），由启用核认的 `/open` 公布，不随场次切换：

- `mark`：画面角标为 `mark-{sequence}`，同一文字的两次实显角标不同；`/screen_frame` 随 `text` 返回 `mark`，`/capture_check` 凭角标定位原实显。此口径下调 `/capture_window` 返回 400 `capture_mode_mismatch`。
- `window`：`/screen_frame` 不返回 `mark`；`/capture_window` 开两拍窗（`end_tick = start_tick + 2`），同场至多一个有效窗，窗内重开返回 409 `window_active`，截止后可用新窗号重开。截止拍之前对首次实显的核认返回 409 `capture_mismatch`，截止拍起照常；窗外取样、窗号不符或文字与该拍可见实显不符同样返回 409 `capture_mismatch`。此口径下提交 `mark` 证据返回 400 `capture_mode_mismatch`。
- 两项证据都给或都不给返回 400 `invalid_capture_evidence`；未启用核认的普通场访问取景接口返回 409 `capture_disabled`；核认场欠截图首执时散场返回 409 `capture_pending`。

样例稿的第 10、20 句实际显示后都写「请跟我走」。假设第 10 句的出画原号是 `s10`、第 20 句是 `s20`，在 `s10` 取景、在 `s20` 已经出画后上传，首执中的 `show_id` 应为 `s10`，`sequence` 应为 `1`。采用无角标口径时，若在第 5 拍为 `s10` 开窗，窗覆盖第 5、6 拍，第 7 拍可以切到 `s20`。

`capture_fixture.py` 提供可控拍钟及单帧取样助手。演练可用 `serve(..., clock=clock)` 让服务端采用与取景器相同的拍钟，从发出取景请求到取回数据期间保持该拍。平时运行使用服务提供的本地整数拍。实显原执在角标/开窗演练中带 `shown_tick`，记录出画当拍。准备阶段、同号复领和接管不改变画面。

`.pointwise-runtime.json` 记录运行入口。`start` 启动环回 HTTP 服务，`GET /healthz` 可探测就绪，`verify` 跑原回归，`demo` 演示原字幕流程。`python3 -B capture_fixture.py` 先演练普通场两次实显在旧取景投影下的区别与相同字段，再演练核认场角标取景、离线上传归号和散场冻结。

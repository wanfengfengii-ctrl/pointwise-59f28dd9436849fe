# 现场截图核认接口

`README.md` 说明已有业务接口。下表约定截图核认所用的 JSON 字段，新业务请求仍使用 POST。

| 路径 | 请求字段 | 成功结果 |
| --- | --- | --- |
| `/open` | 原字段，可选布尔值 `capture`，省略按 `false` | 启用时在原结果中公布 `capture_mode`，值为 `mark` 或 `window` |
| `/screen_frame` | `session_id` | 当前实际可见的 `text`。角标口径同时返回画面上的 `mark` 字符串 |
| `/capture_window` | `session_id`, `window_id` | 无角标口径使用，返回 `window_id`, `start_tick`, `end_tick` |
| `/capture_check` | `session_id`, `capture_id`, `text`, `sample_tick`，再提交 `mark` 或 `window_id` 中适用的一项 | 截图首执，含 `session_id`, `capture_id`, `show_id`, `sequence`, `edition_id` |
| `/read_close` | `manifest_id` | 核认场散场件在原清单结果中增加 `capture`，其值为固定的截图首执 |

`show_id` 对应原实显首执的 `request_id`。窗号和截图号为非空字符串，分别在场内识别原窗及截图。`sample_tick` 是取景当拍的整数拍，窗有效范围含起拍、到截止拍结束且不含截止拍。截图首执的同参判断使用同一场、同一截图号及提交的全部采样字段。

取景器模拟一张读到的画面，保留原样字幕、可见角标及共用拍钟的采样拍。无角标取景时它还随样保留现场开窗得到的窗号。取景证据限这些可观察字段，核认可检查字段间的矛盾，例如甲帧依据搭配「到西厅」。本服务处理 JSON 取景回报。

样例稿的第 10、20 句实际显示后都写「请跟我走」。假设第 10 句的出画原号是 `s10`、第 20 句是 `s20`，在 `s10` 取景、在 `s20` 已经出画后上传，首执中的 `show_id` 应为 `s10`，`sequence` 应为 `1`。采用无角标口径时，若在第 5 拍为 `s10` 开窗，窗覆盖第 5、6 拍，第 7 拍可以切到 `s20`。

`capture_fixture.py` 提供可控拍钟及单帧取样助手。演练可用 `serve(..., clock=clock)` 让服务端采用与取景器相同的拍钟，从发出取景请求到取回数据期间保持该拍。平时运行使用服务提供的本地整数拍。

`.pointwise-runtime.json` 记录运行入口。`start` 启动环回 HTTP 服务，`GET /healthz` 可探测就绪，`verify` 跑原回归，`demo` 演示原字幕流程。`python3 -B capture_fixture.py` 单独演练普通场两次实显在旧取景投影下的区别与相同字段。

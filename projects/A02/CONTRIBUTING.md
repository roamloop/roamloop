# 加一题

挑出能在几十行里说清的真实失误，自制一张无身份数据的表。写清答案次序、整数和字符串类型，另写一份独立算法核对。把同一任务的变体放到同一组。先锁定数据和判定方法，再运行新版本。

在此目录运行 python3 -m unittest。另装 Playwright 后可用 USE_CHROME=1 python3 tests/reader.py 验证 Chrome、Firefox、WebKit。浏览器测试不连接网站。

请勿把服务密钥、账号、私有端点、客户原文和真实报价带到示例。报告问题时只需说明能复现的题、使用的命令、期望值和实际值。

六模型复算用 `python3 cross_retest.py`，原四模型用 `python3 cross_retest.py --original`。在完整源码中，改动入口文案后执行 `python3 make_language.py` 同步英文入口。另运行 `USE_CHROME=1 python3 tests/cross_reader.py` 验证语言切换、试次选择、导出复读和来源隔离。Chrome、Firefox、WebKit 均在离线环境执行。

新增实测请使用单独的记录文件。仅提交可公开的自制任务和经核对的回复。不要把服务地址、请求标识、私有日志或计费凭据带入发布包。

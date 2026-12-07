# bili_comment_limit

监控自己发布的 B 站文字或图文动态。当评论计数超过上限（默认 10 条）时，脚本会按发布时间从早到晚清理一级评论，同一轮可删除多条，每次删除前都会复查评论计数。删除带楼中楼的一级评论时，其回复也会被删除，因此清理后评论数可能低于上限。

## 安装与配置

1. 安装 Python 3，在脚本所在目录打开终端，安装依赖。

   ```powershell
   python -m pip install requests
   ```

2. 在同一目录中编辑 `config.json`，把示例值替换成你的动态 ID 和登录凭证。

   ```json
   {
     "DYNAMIC_ID": "1234567890123456789",
     "sessdata": "你的 SESSDATA 值",
     "csrf": "你的 bili_jct 值"
   }
   ```

   - `DYNAMIC_ID` 是动态链接 `https://t.bilibili.com/<动态ID>` 中的数字，请保留 JSON 字符串的引号。
   - 登录 B 站后，在浏览器开发者工具的 Cookie 存储中查看 `SESSDATA` 和 `bili_jct`，分别填入 `sessdata` 和 `csrf`。请妥善保管含真实凭证的配置文件。
   - 登录账号必须是该动态的发布者。

## 运行

1. 首次运行前，在 `bili_comment_limit.py` 中将 `DRY_RUN` 设为 `True`。
2. 在脚本所在目录运行以下命令。超限并通过检查时，试运行会记录拟删除评论的 ID。

   ```powershell
   python bili_comment_limit.py
   ```

3. 确认目标动态和日志后，按 `Ctrl+C` 停止，将 `DRY_RUN` 改为 `False`，再执行同一命令启用实际删除。脚本当前默认启用实际删除。

日志会同时输出到终端和 `bili_comment.log`。按 `Ctrl+C` 可停止监控。

## 可调参数

在 `bili_comment_limit.py` 的配置区域修改以下参数。

| 参数 | 默认值 | 用途 |
| --- | --- | --- |
| `MAX_COMMENTS` | `10` | 评论计数超过此值时开始清理 |
| `CHECK_INTERVAL` | `5` | 每轮检查后的等待秒数 |
| `DELETE_INTERVAL` | `2` | 删除操作后的额外等待秒数 |
| `DRY_RUN` | `False` | 设为 `True` 时仅记录拟删除的评论 |

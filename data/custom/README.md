# `data/custom/` —— 用户录入的条目

放进这个目录的 JSON 会在**构建时合并进数据库**，因此重跑
`tools/build_data.py` 不会冲掉你自己录的条目。

## 怎么用

1. 生成模板：

   ```bash
   python tools/import_entries.py --template 更新公告.json
   ```

2. 按模板填好新食材 / 新料理（字段说明见 [`docs/录入条目指南.md`](../../docs/录入条目指南.md)）。

3. 先校验、看预览：

   ```bash
   python tools/import_entries.py 更新公告.json
   ```

4. 没问题再正式导入（会写入本目录并自动重建数据库）：

   ```bash
   python tools/import_entries.py 更新公告.json --apply
   ```

## 规则

* 一个 JSON 文件 = 一批更新（`meta.title` 会用作文件名）。
* 同 `id` 的条目**覆盖**内置条目，因此可以用 `--overwrite` 修正官方改过的数值。
* 文件名以 `_` 或 `.` 开头的会被忽略 —— 模板 `_TEMPLATE.json` 就是靠这个规则不被导入。
* 想撤销某次导入，直接删掉对应的 JSON，再重跑：

  ```bash
  python tools/build_data.py && python tools/build_recipes.py
  ```

* 这个目录里的文件是纯数据，运行期工具只读 `data/*.json`，不会读这里。

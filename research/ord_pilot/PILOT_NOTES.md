# ORD 冷启动数据验证

下载日期：2026-10-22。来源：[ORD 官方仓库](https://github.com/open-reaction-database/ord-data)指定的[官方镜像](https://huggingface.co/datasets/open-reaction-database/ord-data)。数据许可：CC-BY-SA-4.0，完整条款保存在 LICENSE；引用信息见 CITATION.cff。解析/映射产物是此批公开数据的派生暂存数据，随附原始来源、许可与改动说明，未混入内部业务数据。

固定 revision：`46980f8cb68aa43ed9707edec319d4eac5a2bfed`。

选择方法：取上游目录中 30 KB–1.5 MB 范围内最小的 4 个完整 parquet。属于有体积偏差的工程验证样本，不能代表整个 ORD，也不是通过挑选高收率记录构造的样本。实际总计 134,303 字节、1,058 个不同 reaction_id。

| 数据集 | 记录 | 温度 | 时间 | 结果注意事项 |
|---|---:|---|---|---|
| Pd_CN_Coupling_Informer_Library | 264 | 264 条有设置值，5 种设置 | 全部有，2 种 | LC/LCMS；264 个 YIELD，87 个为零 |
| Pd-catalyzed Buchwald-Hartwig C-N cross-coupling | 288 | 288 条 AMBIENT | 全部有 | 288 个 AREA；不能在投影中改名为孤立产率或 YIELD |
| HTE Suzuki coupling dataset | 376 | 全部有，同一设置 | 全部有，同一时间 | 376 个显式目标产物测量中 140 个零值；还含副产物和剩余底物测量 |
| Minisci dataset from Roche | 130 | 全部有，4 种设置 | 全部有，14 种 | 128 条有 YIELD；存在多产物；WEIGHT 为测量分析类型 |

总计 770 条含数值温度设置，另 288 条明确环境温度；1,058 条有时间、溶剂角色、输入结构、输出列表结构与文献 DOI 或 URL。768 条至少有一个 YIELD 测量。缺少页码/段落人工核验，全部为 unreviewed。

## 文件说明

- `manifest.json`：每个原始数据文件的版本、URL、字节数与 SHA-256；核对上游 LFS oid。
- `upstream_tree.json`：选择时的公开文件目录快照。
- `*.parquet`：4 个上游原始文件，未改写。
- `decoded_source_records.jsonl`：用官方 protobuf schema 解码后的源记录，保留结构化字段；解码版本见 profile。
- `staging_cases.jsonl`：面向案例模型的试验性投影，保留角色、用量、完整条件、所有测量类型、分析描述、目标产物标记和源 JSON pointer。不是正式可比较库。
- `profile.json`：实测统计、数据集名称、字段存在数量与边界说明。
- `LICENSE`、`CITATION.cff`、`README.md`：上游许可、引用与说明。

`yield_measurements` 统计所有被源记录标为 YIELD 且有百分数值的测量，包括副产物/剩余物料；`explicit_desired_product_*` 只统计源记录明确设 is_desired_product=true 的测量。没有该标记不代表“不是目标产物”，应保留 unknown。

条件的存在率不能等同于温度/时间变化足以支撑优化研究；只有相同温度的实验集不支持比较不同温度效果。零收率测量不等于实验流程执行失败，可能是有效完成的未检出/无目标产物结果。

## 复现

实际使用 chem-ontology 环境中的 DuckDB 和 protobuf。临时安装 `ord-schema==0.9.6` 到 `/private/tmp/chem_ontology_reference/ord_vendor`，未更改 conda 环境已安装包。

```bash
conda activate chem-ontology
python -m pip install --no-deps --target /private/tmp/chem_ontology_reference/ord_vendor ord-schema==0.9.6
ORD_VENDOR_DIR=/private/tmp/chem_ontology_reference/ord_vendor python research/inspect_ord_pilot.py
```

需要 DuckDB 与 protobuf，当前 conda 环境已有。脚本核验 manifest hash、protobuf 可解析性、文件 reaction_id 与消息一致性、跨文件 ID 唯一性和输出计数一致性。没有执行完整 ORD 官方语义验证或化学专家核验。

下载脚本默认固定本次 revision，重现同一数据；可按需指定输出目录。脚本只接触公开来源与 research 文件，不连接项目业务数据库。

## 推荐下一步

先把 264 条 C–N 偶联记录作为首个家族：抽 100 条核验结构、角色、用量、产率口径；核对原论文及 SI 建立字段级证据；按文献/实验系列划分开发和验收数据；再建结构检索和条件比较基线。其余三组用于测试面积与产率混淆、室温、多产物、剩余底物和零收率边界。

映射前不要使用原项目 val.csv 导入器直接导入此批数据：该导入器丢失多种条件和测量语义，且本次已经复现导入计算路径错误。应新增 ORD 适配，复用统一领域写服务和事务校验。

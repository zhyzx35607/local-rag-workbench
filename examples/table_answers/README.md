# 表格问答虚构样例

`orders.csv` 和 `orders.xlsx` 中的 `Orders` 工作表包含虚构数据，用于验证精确的表格计算，不代表真实订单或客户。

以下命令按地区汇总销售额；示例问题使用表格原始列名对应的英文：

```sh
python -m rag_workbench.table_answers ask examples/table_answers/orders.xlsx \
  --sheet Orders \
  --question "What is total sales by region?" \
  --out .smoke/table-answers
```

工作簿还包含 `About` 工作表，说明这些数据为虚构样例。

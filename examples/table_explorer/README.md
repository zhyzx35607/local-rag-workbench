# 表格浏览样例

在资料集的“表格”视图导入任一工作簿，然后选择名为 `Expenses` 或 `Sales` 的工作表。

筛选差旅记录并计算费用总额：

```sh
rag-workbench table-query expenses.xlsx --sheet Expenses --operation sum --metric Amount --filter Category=Travel
```

按地区计算销售总额并保存结果：

```sh
rag-workbench table-query sales.xlsx --sheet Sales --operation sum --metric Revenue --group-by Region --out sales-by-region.csv
```

费用工作簿包含一个金额为空的单元格，可用于验证平均值计算和空值筛选。两个工作簿都包含多个工作表，可用于验证工作表选择。

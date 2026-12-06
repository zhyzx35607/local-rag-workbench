# Table explorer examples

Import either workbook from the collection's **Tables** tab, then choose the worksheet named **Expenses** or **Sales**.

Calculate filtered travel spending:

```sh
rag-workbench table-query expenses.xlsx --sheet Expenses --operation sum --metric Amount --filter Category=Travel
```

Calculate sales totals by region and save the result:

```sh
rag-workbench table-query sales.xlsx --sheet Sales --operation sum --metric Revenue --group-by Region --out sales-by-region.csv
```

The expense workbook includes a blank amount cell for average and blank-filter examples. Both workbooks contain multiple worksheets so sheet selection can be exercised.

# Synthetic table-answer examples

`orders.csv` and the `Orders` worksheet in `orders.xlsx` contain invented sample data for exercising exact table calculations. They do not describe real orders or customers.

```sh
python -m rag_workbench.table_answers ask examples/table_answers/orders.xlsx \
  --sheet Orders \
  --question "What is total sales by region?" \
  --out .smoke/table-answers
```

The workbook also has an `About` worksheet documenting that the data is synthetic.

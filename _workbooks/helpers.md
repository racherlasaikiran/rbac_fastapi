##### CLI: Create an SQLAlchemy model class from an existing table
```
sqlacodegen postgresql+psycopg://postgres:postgres@localhost:5432/rbac_db --tables tbl_classroom > _workbooks/models_derived.py
```


##### SQL: TRUNCATE a table
```
-- in MySQL:
SET foreign_key_checks=0;
TRUNCATE <table_name>;

-- in PostgreSQL:
TRUNCATE <table_name> RESTART IDENTITY CASCADE;
```
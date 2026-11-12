# Invoice header fields

- `status`, `payment_method`, `branch`: filterable, sortable and countable.
- `customer_code`, `customer_name`, `customer_city`, `customer_province`, `customer_country`:
  filterable and sortable, NOT countable.
- `note_text` (free text) and `total_amount` (numeric range): filterable and sortable, never countable.

Keep this list in step with `src/fields.py`: the API rejects a count request on a field that is not countable.

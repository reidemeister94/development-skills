"""Which invoice-header fields the search API lets a client filter, sort and count."""

FILTER_FIELDS = frozenset(
    {
        "status",
        "payment_method",
        "branch",
        "note_text",
        "total_amount",
        "customer_code",
        "customer_name",
        "customer_city",
        "customer_province",
        "customer_country",
    }
)

SORTABLE_FIELDS = frozenset(FILTER_FIELDS)

COUNTABLE_FIELDS = frozenset({"status", "payment_method", "branch"})

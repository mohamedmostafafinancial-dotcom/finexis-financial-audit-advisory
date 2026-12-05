"""Database-level pagination, sorting and search for list endpoints (v1.2.1).

Design contract:
- An endpoint paginates only when the request carries `page` or `page_size`; otherwise it keeps
  its legacy bare-array response (backwards compatibility with older clients and the v1.2.0 tests).
- The paginated response is an envelope:
  {"items": [...], "page", "page_size", "total_records", "total_pages", "has_next", "has_prev"}
  computed with SQL COUNT + LIMIT/OFFSET. Records are never pulled into Python to be sliced.
- `sort_by` is whitelisted per endpoint: unknown columns are rejected with 400, never interpolated.
- `q` searches across whitelisted text columns with ILIKE (case-insensitive on SQLite and PostgreSQL).
- A `page` beyond the last page is a 400 (invalid page number), except when there are no records.
"""
from sqlalchemy import or_

def _err(status, msg):
    from .app import HttpError   # lazy: app imports this module first
    return HttpError(status, msg)

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 200

def wanted(h):
    return any(h.get_argument(k, None) is not None for k in ("page", "page_size"))

def params(h):
    try:
        page = int(h.get_argument("page", "1"))
        size = int(h.get_argument("page_size", str(DEFAULT_PAGE_SIZE)))
    except (TypeError, ValueError):
        raise _err(400, "page and page_size must be integers")
    if page < 1:
        raise _err(400, "page must be 1 or greater")
    if size < 1 or size > MAX_PAGE_SIZE:
        raise _err(400, f"page_size must be between 1 and {MAX_PAGE_SIZE}")
    order = (h.get_argument("order", "asc") or "asc").lower()
    if order not in ("asc", "desc"):
        raise _err(400, "order must be asc or desc")
    return page, size, h.get_argument("sort_by", None), order

def search_filter(h, *cols):
    s = (h.get_argument("q", "") or "").strip()
    if not s:
        return None
    return or_(*[c.ilike("%" + s.replace("%", "").replace("_", "") + "%") for c in cols if c is not None])

def apply(h, q, sortable, default_sort=None, serializer=None):
    """q: tenant/filter-scoped SQLAlchemy query. sortable: {public_name: column}.
    Returns the pagination envelope. The caller passes serializer=row (or a custom fn)."""
    page, size, sort_by, order = params(h)
    col = default_sort
    if sort_by:
        if sort_by not in sortable:
            raise _err(400, f"sort_by must be one of {sorted(sortable)}")
        col = sortable[sort_by]
    total = q.order_by(None).count()
    if col is not None:
        q = q.order_by(col.desc() if order == "desc" else col.asc())
    pages = (total + size - 1) // size
    if pages and page > pages:
        raise _err(400, f"page {page} is beyond the last page ({pages})")
    items = q.offset((page - 1) * size).limit(size).all()
    ser = serializer or (lambda o: o)
    return {"items": [ser(o) for o in items], "page": page, "page_size": size,
            "total_records": total, "total_pages": pages, "has_next": page < pages, "has_prev": page > 1}

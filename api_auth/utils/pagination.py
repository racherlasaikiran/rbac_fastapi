import math
from settings import env

# As an alternative to fastapi pagination, offset and limit can be applied for customised output
# instead of route, pass Request object directly, no need of API_BASE_URL invocation

def paginate(queryset: any, page: int, size:int, route: str, transformer=None):
    total_records = queryset.count()
    total_pages = max(1, math.ceil(total_records / size))
    items = (
        queryset
            .offset((page - 1) * size)
            .limit(size)
            .all()
    )
    if transformer:
        items = transformer(items)
    previous = (
        f"{env.get('API_BASE_URL')}/{route}?page={page-1}&size={size}"
        if page > 1 else None
    )
    next = (
        f"{env.get('API_BASE_URL')}/{route}?page={page+1}&size={size}"
        if page < total_pages else None
    )
    return {
        "data": items,
        "page_info": {
            "current": page,
            "previous": previous,
            "next": next,
            "total_pages": total_pages,
            "total_records": total_records,
            "page_size": size
        }
    }

"""Help tests that compare whole bodies, apart from their links."""

type Json = dict[str, Json] | list[Json] | str | int | float | bool | None


def without_links(body: Json) -> Json:
    """Return a body without the `links` of each object in it, at any depth."""
    if isinstance(body, dict):
        return {
            key: without_links(value)
            for key, value in body.items()
            if key != "links"
        }
    if isinstance(body, list):
        return [without_links(item) for item in body]
    return body

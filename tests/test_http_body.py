"""Row counts follow the response shape."""

from v2.http_body import item_count, read_body


class Response:
    def __init__(self, payload, text: str = "") -> None:
        self.payload = payload
        self.text = text

    def json(self):
        if not isinstance(self.payload, (dict, list)):
            raise ValueError("not json")
        return self.payload


def test_item_count_follows_the_response_shape() -> None:
    assert item_count([{"a": 1}, {"a": 2}]) == 2
    assert item_count({"option_contracts": [{}], "next_page_token": None}) == 1
    assert item_count({"bars": {"AAPL": [{}, {}, {}], "MSFT": [{}]}}) == 4
    assert item_count({"cik": "320193", "facts": {}}) == 1
    assert item_count("hello") == 1
    assert item_count("") == 0


def test_read_body_marks_bad_json() -> None:
    body, n_items, bad = read_body(Response("<html>nope</html>"), True)
    assert body is None
    assert n_items is None
    assert bad is True
    text, count, bad_text = read_body(Response(None, "plain"), False)
    assert text == "plain"
    assert count == 1
    assert bad_text is False

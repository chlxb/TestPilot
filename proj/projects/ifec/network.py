def inspect_json(body, item, errors):
    """IFEC 的接口可能在 HTTP 200 内返回业务失败。"""
    if isinstance(body, dict) and "code" in body:
        item["code"] = body["code"]
        if body["code"] != 200:
            errors.append(f"{item['path']} code={body['code']}")

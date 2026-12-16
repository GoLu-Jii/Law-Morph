import json

import httpx

from .prompts import SYSTEM


class ModelUnavailable(Exception):
    pass


class InvalidSelection(Exception):
    pass


def select_passage(settings, question, evidence):
    passages = [
        {"passage": i, "document": row["title"], "provision": f"{row['kind']} {row['number']}",
         "heading": row["heading"], "text": row["quote"]}
        for i, row in enumerate(evidence, 1)
    ]
    headers = {"Authorization": f"Bearer {settings.api_key}"} if settings.api_key else {}
    try:
        response = httpx.post(f"{settings.endpoint}/chat/completions", headers=headers, timeout=60,
                              json={"model": settings.model, "temperature": 0, "max_tokens": 32,
                                    "response_format": {"type": "json_object"},
                                    "messages": [{"role": "system", "content": SYSTEM},
                                                 {"role": "user", "content": json.dumps(
                                                     {"question": question, "passages": passages}, ensure_ascii=False)}]})
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise ModelUnavailable("Check the configured model server, model name and access key.") from exc
    try:
        content = response.json()["choices"][0]["message"]["content"]
        selection = json.loads(content)["passage"]
        if type(selection) is not int or not 0 <= selection <= len(evidence):
            raise ValueError
        return selection
    except (ValueError, IndexError, TypeError, KeyError) as exc:
        raise InvalidSelection("The model did not return a valid evidence selection.") from exc

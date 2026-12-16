from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
    document_id: int | None = Field(default=None, gt=0)

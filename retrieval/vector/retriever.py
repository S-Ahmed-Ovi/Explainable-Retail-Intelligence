from typing import Any


class VectorRetriever:
    """
    Retrieves semantic business knowledge from a vector store.
    """

    def retrieve(
        self,
        question: str,
    ) -> dict[str, Any]:
        """
        Retrieve relevant business rules and notes.

        Currently this is mock data.
        Later this will connect to the actual vector database.
        """

        return {
            "source": "vector",
            "question": question,
            "documents": [
                {
                    "title": "Out-of-Stock Sales Rule",
                    "content": (
                        "A decrease in product availability can contribute "
                        "to lower sales."
                    ),
                },
                {
                    "title": "Expected Sales Rule",
                    "content": (
                        "Expected sales can be used as a baseline "
                        "for identifying sales performance gaps."
                    ),
                },
            ],
            "status": "mock",
        }
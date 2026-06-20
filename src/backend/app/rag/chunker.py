from langchain_text_splitters import RecursiveCharacterTextSplitter


class Chunker:
    SEPARATORS = ["\n\n", "\n", "。", "，", "；", "：", " ", ""]

    def __init__(self, chunk_size: int = 512, chunk_overlap: int = 64):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=self.SEPARATORS,
            length_function=self._token_count,
        )

    def split(self, text: str) -> list[dict]:
        chunks = self._splitter.split_text(text)
        return [
            {"index": i, "content": chunk, "token_count": self._token_count(chunk)}
            for i, chunk in enumerate(chunks)
        ]

    @staticmethod
    def _token_count(text: str) -> int:
        return len(text)

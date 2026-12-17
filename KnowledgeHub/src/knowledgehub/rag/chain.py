from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.output_parsers import StrOutputParser
from src.knowledgehub.rag.prompts import rag_prompt


# timeout: the request gives up after 25 seconds. max_retries=0: the library's own retries are off,
# so the only retries are the two in reliability/retry.py.
llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", temperature=0, timeout=25, max_retries=0)


rag_chain = rag_prompt | llm | StrOutputParser()
